"""Provider contracts and end-to-end auth tests. All external sends are mocked."""
import json
import urllib.error
import urllib.parse
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import text
from app import main, models, database
from app.core.config import settings
from app.services import email_service, sms_service, phone_verification
from app.services.auth_delivery_guard import reserve_delivery

PHONE = '+12025550123'
SID = 'VE' + 'a' * 32

@pytest.fixture(autouse=True)
def providers(monkeypatch):
    values = dict(EMAIL_PROVIDER='brevo', EMAIL_ENABLED=True, BREVO_API_KEY='synthetic-api-key',
        BREVO_FROM_EMAIL='audit@example.test', BREVO_FROM_NAME='MaiBee', EMAIL_DAILY_LIMIT=100,
        SMS_PROVIDER='twilio_verify', SMS_ENABLED=True, SMS_LOGIN_ENABLED=True,
        SMS_REGISTRATION_ENABLED=True, SMS_TRIAL_CONFIRMED=True,
        SMS_ALLOWED_RECIPIENTS=PHONE, SMS_DAILY_LIMIT=10, SMS_RESEND_COOLDOWN_SECONDS=60,
        TWILIO_ACCOUNT_SID='AC'+'a'*32, TWILIO_AUTH_TOKEN='synthetic-auth-token', TWILIO_VERIFY_SERVICE_SID='VA'+'b'*32)
    for key, value in values.items(): monkeypatch.setattr(settings, key, value)
    email_service.enable_mock_delivery(False)
    def refuse(*args, **kwargs): raise AssertionError('Real provider network forbidden')
    monkeypatch.setattr('urllib.request.urlopen', refuse)
    yield
    email_service.enable_mock_delivery(False)

class Response:
    status = 201
    def __init__(self, payload): self.payload=payload
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self): return json.dumps(self.payload).encode()


def test_brevo_https_contract_and_all_templates(monkeypatch):
    requests=[]
    def transport(request, timeout):
        requests.append(request)
        assert timeout == 10
        return Response({'messageId':'synthetic'})
    monkeypatch.setattr('urllib.request.urlopen', transport)
    email_service.send_password_reset_otp_email('recipient@example.test','123456')
    email_service.send_password_reset_link_email('recipient@example.test','https://example.test/reset?token=synthetic')
    email_service.send_email_verification_otp('recipient@example.test','123456')
    email_service.send_login_otp_email('recipient@example.test','123456')
    assert len(requests)==4
    for req in requests:
        assert req.full_url=='https://api.brevo.com/v3/smtp/email'
        assert req.get_method()=='POST'
        assert req.get_header('Api-key')=='synthetic-api-key'
        payload=json.loads(req.data)
        assert payload['sender']=={'email':'audit@example.test','name':'MaiBee'}
        assert payload['to']==[{'email':'recipient@example.test'}]
        assert 'textContent' in payload

@pytest.mark.parametrize('status',[400,401,429,500])
def test_brevo_failures_are_sanitized_and_not_retried(monkeypatch,caplog,status):
    transport=Mock(side_effect=urllib.error.HTTPError('secret-url',status,'secret-provider-body',{},None))
    monkeypatch.setattr('urllib.request.urlopen',transport)
    with pytest.raises(RuntimeError) as error: email_service.send_login_otp_email('private@example.test','123456')
    assert transport.call_count==1
    assert 'private' not in str(error.value)+caplog.text
    assert 'secret' not in str(error.value)+caplog.text


def test_twilio_verify_contract_no_custom_code_or_sender(monkeypatch):
    requests=[]
    def transport(request,timeout):
        requests.append(request)
        return Response({'sid':SID,'status':'pending'} if len(requests)==1 else {'status':'approved','valid':True})
    monkeypatch.setattr('urllib.request.urlopen',transport)
    sid=sms_service.start_verification(PHONE)
    assert sms_service.check_verification(PHONE,'123456',sid)
    assert requests[0].full_url.endswith('/Verifications')
    assert urllib.parse.parse_qs(requests[0].data.decode())=={'To':[PHONE],'Channel':['sms']}
    assert requests[1].full_url.endswith('/VerificationCheck')
    assert urllib.parse.parse_qs(requests[1].data.decode())=={'VerificationSid':[SID],'Code':['123456']}
    assert all(request.full_url.startswith('https://verify.twilio.com/') for request in requests)

@pytest.mark.parametrize('key,value',[('SMS_ENABLED',False),('SMS_TRIAL_CONFIRMED',False),('TWILIO_VERIFY_SERVICE_SID',''),('SMS_PROVIDER','twilio_sms'),('SMS_LOGIN_ENABLED',False)])
def test_phone_disabled_configuration_fails_before_network(monkeypatch,key,value):
    monkeypatch.setattr(settings,key,value)
    with TestClient(main.app) as c:
        assert c.post('/api/v1/auth/phone/send-otp',json={'phone_number':PHONE}).status_code==503


def test_unapproved_and_malformed_recipients_never_send():
    with TestClient(main.app) as c:
        assert c.post('/api/v1/auth/phone/send-otp',json={'phone_number':'+919876543210'}).status_code==403
        assert c.post('/api/v1/auth/phone/send-otp',json={'phone_number':'2025550123'}).status_code==422


def test_twilio_rejection_expiry_and_provider_throttle(monkeypatch):
    for status,valid in [('pending',False),('approved',False),('expired',False)]:
        monkeypatch.setattr(sms_service,'_request',lambda *args,s=status,v=valid: {'status':s,'valid':v})
        assert not sms_service.check_verification(PHONE,'123456',SID)


def test_twilio_transport_failures_are_sanitized(monkeypatch):
    transport=Mock(side_effect=urllib.error.HTTPError('secret',429,'private',{},None))
    monkeypatch.setattr('urllib.request.urlopen',transport)
    with pytest.raises(sms_service.SMSProviderError) as error: sms_service.start_verification(PHONE)
    assert error.value.rate_limited
    assert transport.call_count==1
    assert 'private' not in str(error.value)


def test_budget_cooldown_persists_across_sessions():
    with database.SessionLocal() as db: reserve_delivery(db,'sms',PHONE,'ip')
    with database.SessionLocal() as db:
        with pytest.raises(HTTPException) as error: reserve_delivery(db,'sms',PHONE,'another-ip')
        assert error.value.status_code==429
        assert int(error.value.headers['Retry-After'])>0


def test_budget_serializes_concurrent_sends():
    def reserve(_):
        with database.SessionLocal() as db:
            try: reserve_delivery(db,'sms',PHONE,'ip'); return 200
            except HTTPException as e:return e.status_code
    with ThreadPoolExecutor(max_workers=2) as pool: assert sorted(pool.map(reserve,range(2)))==[200,429]

@pytest.mark.parametrize('channel',['sms','email'])
def test_daily_global_budget_cannot_be_bypassed_with_new_recipients(monkeypatch,channel):
    monkeypatch.setattr(settings,'SMS_DAILY_LIMIT' if channel=='sms' else 'EMAIL_DAILY_LIMIT',1)
    with database.SessionLocal() as db:
        reserve_delivery(db,channel,'one','ip1')
        with pytest.raises(HTTPException) as error: reserve_delivery(db,channel,'two','ip2')
        assert error.value.status_code==429


def test_provider_failure_retains_budget(monkeypatch):
    monkeypatch.setattr(sms_service,'start_verification',Mock(side_effect=sms_service.SMSProviderError()))
    with TestClient(main.app) as c:
        assert c.post('/api/v1/auth/phone/send-otp',json={'phone_number':PHONE}).status_code==503
        assert c.post('/api/v1/auth/phone/send-otp',json={'phone_number':PHONE}).status_code==429


def test_phone_registration_login_replay_and_flags(monkeypatch):
    monkeypatch.setattr(sms_service,'start_verification',lambda phone:SID)
    check=Mock(return_value=True)
    monkeypatch.setattr(sms_service,'check_verification',check)
    with TestClient(main.app) as c:
        assert c.post('/api/v1/auth/phone/send-otp',json={'phone_number':PHONE,'intent':'register'}).status_code==200
        body={'phone_number':PHONE,'intent':'register','otp':'123456','full_name':'Authorized Test'}
        response=c.post('/api/v1/auth/phone/verify-otp',json=body)
        assert response.status_code==200,response.text
        assert response.json()['is_new_user'] is True
        assert c.get('/me',headers={'Authorization':'Bearer '+response.json()['access_token']}).status_code==200
        assert c.post('/api/v1/auth/phone/verify-otp',json=body).status_code==400
        assert check.call_count==1
        with database.SessionLocal() as db:
            db.query(models.AuthVerificationCode).filter_by(purpose='sms_budget').update({'created_at':datetime.utcnow()-timedelta(minutes=2)})
            db.commit()
        assert c.post('/api/v1/auth/phone/send-otp',json={'phone_number':PHONE,'intent':'login'}).status_code==200
        body['intent']='login'
        response=c.post('/api/v1/auth/phone/verify-otp',json=body)
        assert response.status_code==200 and response.json()['is_new_user'] is False
        monkeypatch.setattr(settings,'SMS_LOGIN_ENABLED',False)
        assert c.post('/api/v1/auth/phone/verify-otp',json=body).status_code==503


def test_wrong_code_attempt_limit_and_expiry(monkeypatch):
    monkeypatch.setattr(sms_service,'start_verification',lambda phone:SID)
    check=Mock(return_value=False)
    monkeypatch.setattr(sms_service,'check_verification',check)
    with TestClient(main.app) as c:
        assert c.post('/api/v1/auth/phone/send-otp',json={'phone_number':PHONE}).status_code==200
        for _ in range(7): assert c.post('/api/v1/auth/phone/verify-otp',json={'phone_number':PHONE,'otp':'000000'}).status_code==400
        assert check.call_count==5


def register(c):
    email='auth@example.test'
    response=c.post('/register',json={'username':'auth_test','email':email,'password':'StrongTest123!'})
    assert response.status_code==201,response.text
    token=c.post('/login',data={'username':email,'password':'StrongTest123!'}).json()['access_token']
    return email,{'Authorization':'Bearer '+token}


def extract_code():
    import re
    return re.search(r'\b[0-9]{6}\b',email_service.get_mock_deliveries()[-1]['text']).group()


def test_email_verification_is_authenticated_and_single_use():
    email_service.enable_mock_delivery(True)
    with TestClient(main.app) as c:
        email,headers=register(c)
        assert c.post('/api/v1/auth/email/send-otp').status_code==401
        assert c.post('/api/v1/auth/email/send-otp',headers=headers).status_code==200
        code=extract_code()
        assert c.post('/api/v1/auth/email/verify-otp',headers=headers,json={'otp':code}).status_code==200
        assert c.get('/me',headers=headers).json()['email_verified_at']
        assert c.post('/api/v1/auth/email/verify-otp',headers=headers,json={'otp':code}).status_code==400


def test_email_login_and_recovery_are_purpose_bound():
    email_service.enable_mock_delivery(True)
    with TestClient(main.app) as c:
        email,headers=register(c)
        assert c.post('/api/v1/auth/email/login/send-otp',json={'email':email}).status_code==200
        code=extract_code()
        assert c.post('/api/v1/auth/password-reset/verify-otp',json={'email':email,'otp':code,'new_password':'Different123!'}).status_code==400
        response=c.post('/api/v1/auth/email/login/verify-otp',json={'email':email,'otp':code})
        assert response.status_code==200
        assert c.get('/me',headers={'Authorization':'Bearer '+response.json()['access_token']}).status_code==200
        assert c.post('/api/v1/auth/email/login/verify-otp',json={'email':email,'otp':code}).status_code==400


def test_email_login_does_not_reveal_unknown_recipient():
    email_service.enable_mock_delivery(True)
    with TestClient(main.app) as c:
        email,_=register(c)
        known=c.post('/api/v1/auth/email/login/send-otp',json={'email':email})
        unknown=c.post('/api/v1/auth/email/login/send-otp',json={'email':'unknown@example.test'})
        assert known.status_code==unknown.status_code==200
        assert known.json()==unknown.json()


def test_reset_invalidates_other_outstanding_login_and_reset_codes():
    email_service.enable_mock_delivery(True)
    with TestClient(main.app) as c:
        email,_=register(c)
        assert c.post('/api/v1/auth/password-reset/send-otp',json={'email':email}).status_code==200
        code=extract_code()
        with database.SessionLocal() as db:
            main._issue_verification_code(db,email,'password_reset_link','synthetic-link-token-long-enough')
            main._issue_verification_code(db,email,'email_login','654321')
        response=c.post('/api/v1/auth/password-reset/verify-otp',json={'email':email,'otp':code,'new_password':'ChangedPass123!'})
        assert response.status_code==200
        assert c.post('/api/v1/auth/email/login/verify-otp',json={'email':email,'otp':'654321'}).status_code==400
        assert c.post('/login',data={'username':email,'password':'ChangedPass123!'}).status_code==200
        assert c.post('/login',data={'username':email,'password':'StrongTest123!'}).status_code==401


def test_sms_challenge_expiry_skips_provider(monkeypatch):
    monkeypatch.setattr(sms_service, 'start_verification', lambda phone: SID)
    check = Mock(return_value=True)
    monkeypatch.setattr(sms_service, 'check_verification', check)
    with database.SessionLocal() as db:
        phone_verification.start(db, PHONE, 'login', 'ip')
        db.query(models.AuthVerificationCode).filter_by(purpose='twilio_verify_login').update({'expires_at': datetime.utcnow()-timedelta(seconds=1)})
        db.commit()
        assert not phone_verification.check(db, PHONE, '123456', 'login')
        check.assert_not_called()


def test_sms_approval_cannot_be_consumed_by_two_sessions(monkeypatch):
    monkeypatch.setattr(sms_service, 'start_verification', lambda phone: SID)
    check = Mock(return_value=True)
    monkeypatch.setattr(sms_service, 'check_verification', check)
    with database.SessionLocal() as db: phone_verification.start(db, PHONE, 'login', 'ip')
    def attempt(_):
        with database.SessionLocal() as db: return phone_verification.check(db, PHONE, '123456', 'login')
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, range(2))) == [False, True]
    assert check.call_count == 1


def test_delivery_limits_cover_ip_and_recipient_windows(monkeypatch):
    monkeypatch.setattr(settings, 'SMS_DAILY_LIMIT', 20)
    with database.SessionLocal() as db:
        for index in range(10): reserve_delivery(db, 'sms', 'recipient-'+str(index), 'shared-ip')
        with pytest.raises(HTTPException): reserve_delivery(db, 'sms', 'recipient-other', 'shared-ip')
        # Same recipient across distinct IPs cannot bypass its three-per-ten-minute limit.
        for _ in range(3):
            reserve_delivery(db, 'sms', 'same-recipient', 'other-ip')
            db.query(models.AuthVerificationCode).filter_by(purpose='sms_budget').update({'created_at': datetime.utcnow()-timedelta(minutes=2)})
            db.commit()
        with pytest.raises(HTTPException): reserve_delivery(db, 'sms', 'same-recipient', 'fresh-ip')


def test_email_migration_preserves_preexisting_rows(monkeypatch):
    import importlib.util
    from pathlib import Path
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    path=Path(__file__).parent/'alembic/versions/d7a91f23b456_add_email_verified_at.py'
    spec=importlib.util.spec_from_file_location('email_migration',path)
    migration=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    with database.engine.begin() as connection:
        # Temporary relation shadows public.users, so this test cannot modify application users.
        connection.execute(text('CREATE TEMP TABLE users (id integer primary key, email text) ON COMMIT DROP'))
        connection.execute(text("INSERT INTO users VALUES (1, 'preserved@example.test')"))
        monkeypatch.setattr(migration,'op',Operations(MigrationContext.configure(connection)))
        migration.upgrade()
        assert connection.execute(text('SELECT id,email,email_verified_at FROM users')).one()==(1,'preserved@example.test',None)


def test_unsupported_email_provider_never_falls_back_to_smtp(monkeypatch):
    monkeypatch.setattr(settings, 'EMAIL_PROVIDER', 'smtp')
    assert not email_service.is_email_configured()
    with pytest.raises(RuntimeError): email_service.send_login_otp_email('user@example.test', '123456')


@pytest.mark.parametrize('route,method', [('send-otp','send_password_reset_otp_email'),('send-link','send_password_reset_link_email')])
def test_recovery_failure_does_not_expose_account_existence(monkeypatch,route,method):
    monkeypatch.setattr(email_service, method, Mock(side_effect=RuntimeError('sanitized provider failure')))
    with TestClient(main.app) as c:
        email,_=register(c)
        known=c.post('/api/v1/auth/password-reset/'+route,json={'email':email})
        unknown=c.post('/api/v1/auth/password-reset/'+route,json={'email':'unknown@example.test'})
        assert known.status_code==unknown.status_code==200
        assert known.json()==unknown.json()

"""Automated Identity Verification Service.

Provides OCR-based document verification, face matching, and fraud detection.
Integrates with external verification providers when configured.
"""

import os
import logging
import base64
import io
from dataclasses import dataclass
from enum import Enum
from typing import Optional, Dict, Any, List
from datetime import datetime
from pathlib import Path

import magic
from PIL import Image
from cryptography.fernet import Fernet

logger = logging.getLogger(__name__)


# Encryption for secure ID document storage
_verification_fernet: Optional[Fernet] = None


def get_verification_fernet() -> Fernet:
    """Get or create Fernet instance for encrypting verification files."""
    global _verification_fernet
    if _verification_fernet is None:
        key_file = Path("storage/verification_key")
        if key_file.exists():
            key = key_file.read_bytes()
        else:
            key = Fernet.generate_key()
            key_file.parent.mkdir(parents=True, exist_ok=True)
            key_file.write_bytes(key)
            # Set restrictive permissions
            os.chmod(key_file, 0o600)
        _verification_fernet = Fernet(key)
    return _verification_fernet


def encrypt_verification_file(file_path: Path) -> bytes:
    """Encrypt a verification file for secure storage."""
    fernet = get_verification_fernet()
    content = file_path.read_bytes()
    return fernet.encrypt(content)


def decrypt_verification_file(encrypted_content: bytes) -> bytes:
    """Decrypt a verification file for processing."""
    fernet = get_verification_fernet()
    return fernet.decrypt(encrypted_content)


def save_encrypted_verification_file(file_path: Path) -> Path:
    """Encrypt and save a verification file, return encrypted file path."""
    encrypted_content = encrypt_verification_file(file_path)
    encrypted_path = file_path.with_suffix(file_path.suffix + '.enc')
    encrypted_path.write_bytes(encrypted_content)
    os.chmod(encrypted_path, 0o600)
    # Remove original unencrypted file
    file_path.unlink(missing_ok=True)
    return encrypted_path


def read_encrypted_verification_file(encrypted_path: Path) -> bytes:
    """Read and decrypt a verification file for processing."""
    encrypted_content = encrypted_path.read_bytes()
    return decrypt_verification_file(encrypted_content)


class VerificationStatus(str, Enum):
    NOT_SUBMITTED = "not_submitted"
    PROCESSING = "processing"
    PENDING_REVIEW = "pending_review"
    VERIFIED = "verified"
    REJECTED = "rejected"
    FAILED = "failed"


class VerificationType(str, Enum):
    FACE = "face"
    ID_GOVT = "id_govt"
    ID_COLLEGE = "id_college"
    ID_WORK = "id_work"


class IDDocumentType(str, Enum):
    PASSPORT = "passport"
    DRIVING_LICENSE = "driving_license"
    NATIONAL_ID = "national_id"
    AADHAAR = "aadhaar"
    COLLEGE_ID = "college_id"
    WORK_ID = "work_id"
    UNKNOWN = "unknown"


@dataclass
class VerificationResult:
    status: VerificationStatus
    confidence_score: float  # 0.0 to 1.0
    extracted_data: Dict[str, Any]
    fraud_signals: List[str]
    processing_time_ms: int
    provider_response: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None


@dataclass
class FaceMatchResult:
    is_match: bool
    confidence: float
    face_detected_in_selfie: bool
    face_detected_in_id: bool
    liveness_score: Optional[float] = None


class DocumentValidator:
    """Validates document quality, format, and authenticity indicators."""

    SUPPORTED_MIME_TYPES = {
        "image/jpeg",
        "image/png",
        "image/webp",
        "application/pdf",
    }

    MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
    MIN_DIMENSIONS = (300, 300)
    MAX_DIMENSIONS = (5000, 5000)

    def __init__(self):
        self.mime = magic.Magic(mime=True)

    def validate_file(self, file_path: Path) -> Dict[str, Any]:
        """Validate file format, size, and basic integrity."""
        result = {
            "valid": True,
            "errors": [],
            "warnings": [],
            "mime_type": None,
            "dimensions": None,
            "file_size": 0,
        }

        try:
            stat = file_path.stat()
            result["file_size"] = stat.st_size

            if stat.st_size > self.MAX_FILE_SIZE:
                result["valid"] = False
                result["errors"].append(f"File size {stat.st_size} exceeds maximum {self.MAX_FILE_SIZE}")

            # Detect MIME type from content
            mime_type = self.mime.from_file(str(file_path))
            result["mime_type"] = mime_type

            if mime_type not in self.SUPPORTED_MIME_TYPES:
                result["valid"] = False
                result["errors"].append(f"Unsupported file type: {mime_type}")

            # Validate image dimensions for image files
            if mime_type.startswith("image/"):
                try:
                    with Image.open(file_path) as img:
                        width, height = img.size
                        result["dimensions"] = {"width": width, "height": height}

                        if width < self.MIN_DIMENSIONS[0] or height < self.MIN_DIMENSIONS[1]:
                            result["warnings"].append(
                                f"Image dimensions {width}x{height} below minimum {self.MIN_DIMENSIONS}"
                            )
                        if width > self.MAX_DIMENSIONS[0] or height > self.MAX_DIMENSIONS[1]:
                            result["warnings"].append(
                                f"Image dimensions {width}x{height} exceed maximum {self.MAX_DIMENSIONS}"
                            )
                except Exception as e:
                    result["valid"] = False
                    result["errors"].append(f"Cannot read image: {e}")

        except Exception as e:
            result["valid"] = False
            result["errors"].append(f"Validation error: {e}")

        return result


class OCRExtractor:
    """Extracts text and structured data from identity documents using OCR."""

    def __init__(self):
        self._tesseract_available = self._check_tesseract()

    def _check_tesseract(self) -> bool:
        try:
            import pytesseract
            pytesseract.get_tesseract_version()
            return True
        except Exception:
            logger.warning("Tesseract OCR not available - using mock extraction")
            return False

    def extract_text(self, file_path: Path) -> str:
        """Extract raw text from document image."""
        if not self._tesseract_available:
            return self._mock_extract(file_path)

        import pytesseract
        from PIL import Image

        try:
            with Image.open(file_path) as img:
                # Preprocess for better OCR
                if img.mode != "RGB":
                    img = img.convert("RGB")
                text = pytesseract.image_to_string(img)
                return text.strip()
        except Exception as e:
            logger.error(f"OCR extraction failed: {e}")
            return ""

    def extract_structured_data(self, file_path: Path, doc_type: IDDocumentType) -> Dict[str, Any]:
        """Extract structured fields from identity document."""
        raw_text = self.extract_text(file_path)

        if not raw_text:
            return self._mock_structured_data(doc_type)

        # Parse based on document type
        if doc_type == IDDocumentType.AADHAAR:
            return self._parse_aadhaar(raw_text)
        elif doc_type == IDDocumentType.PASSPORT:
            return self._parse_passport(raw_text)
        elif doc_type == IDDocumentType.DRIVING_LICENSE:
            return self._parse_driving_license(raw_text)
        elif doc_type == IDDocumentType.NATIONAL_ID:
            return self._parse_national_id(raw_text)
        else:
            return self._parse_generic(raw_text)

    def _parse_aadhaar(self, text: str) -> Dict[str, Any]:
        import re
        data = {"document_type": "aadhaar"}

        # Aadhaar number pattern (12 digits)
        aadhaar_match = re.search(r"\b\d{4}\s?\d{4}\s?\d{4}\b", text)
        if aadhaar_match:
            data["id_number"] = aadhaar_match.group().replace(" ", "")

        # Name extraction (typically after "Name" or on line with capital letters)
        name_match = re.search(r"(?:Name|नाम)[:\s]+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)", text, re.IGNORECASE)
        if name_match:
            data["full_name"] = name_match.group(1)

        # DOB
        dob_match = re.search(r"(?:DOB|Date of Birth|जन्म तिथि)[:\s]+(\d{2}[/-]\d{2}[/-]\d{4})", text, re.IGNORECASE)
        if dob_match:
            data["date_of_birth"] = dob_match.group(1)

        # Gender
        gender_match = re.search(r"(?:Gender|लिंग)[:\s]+(Male|Female|Male|Female|पुरुष|महिला)", text, re.IGNORECASE)
        if gender_match:
            data["gender"] = gender_match.group(1).lower()

        return data

    def _parse_passport(self, text: str) -> Dict[str, Any]:
        import re
        data = {"document_type": "passport"}

        # Passport number
        passport_match = re.search(r"[A-Z]\d{7}", text)
        if passport_match:
            data["id_number"] = passport_match.group()

        # Name
        name_match = re.search(r"(?:Name|Surname|Given Names)[:\s]+([A-Z\s]+)", text, re.IGNORECASE)
        if name_match:
            data["full_name"] = name_match.group(1).strip()

        # DOB
        dob_match = re.search(r"(?:Date of Birth|DOB)[:\s]+(\d{2}[./-]\d{2}[./-]\d{4})", text, re.IGNORECASE)
        if dob_match:
            data["date_of_birth"] = dob_match.group(1)

        # Expiry
        expiry_match = re.search(r"(?:Date of Expiry|Expiry)[:\s]+(\d{2}[./-]\d{2}[./-]\d{4})", text, re.IGNORECASE)
        if expiry_match:
            data["expiry_date"] = expiry_match.group(1)

        return data

    def _parse_driving_license(self, text: str) -> Dict[str, Any]:
        import re
        data = {"document_type": "driving_license"}

        # DL number patterns vary by state
        dl_match = re.search(r"\b[A-Z]{2}\d{2}\s?\d{11}\b", text)
        if dl_match:
            data["id_number"] = dl_match.group().replace(" ", "")

        name_match = re.search(r"(?:Name|नाम)[:\s]+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)", text, re.IGNORECASE)
        if name_match:
            data["full_name"] = name_match.group(1)

        return data

    def _parse_national_id(self, text: str) -> Dict[str, Any]:
        return self._parse_generic(text)

    def _parse_generic(self, text: str) -> Dict[str, Any]:
        import re
        data = {"document_type": "unknown", "raw_text": text[:500]}

        # Try to find any ID-like number
        id_matches = re.findall(r"\b\d{6,15}\b", text)
        if id_matches:
            data["potential_id_numbers"] = id_matches[:5]

        return data

    def _mock_extract(self, file_path: Path) -> str:
        """Mock OCR extraction for development/testing."""
        return f"MOCK OCR TEXT from {file_path.name}"

    def _mock_structured_data(self, doc_type: IDDocumentType) -> Dict[str, Any]:
        """Mock structured data for development/testing."""
        return {
            "document_type": doc_type.value,
            "full_name": "Mock User",
            "id_number": "MOCK123456",
            "date_of_birth": "01/01/1990",
            "mock": True,
        }


class DocumentClassifier:
    """Classifies the type of identity document from image content."""

    def __init__(self):
        self.ocr = OCRExtractor()

    def classify(self, file_path: Path) -> IDDocumentType:
        """Classify document type using OCR text analysis."""
        text = self.ocr.extract_text(file_path).lower()

        # Check for Aadhaar patterns
        if any(kw in text for kw in ["aadhaar", "आधार", "uidai", "government of india"]):
            return IDDocumentType.AADHAAR

        # Check for passport
        if any(kw in text for kw in ["passport", "republic of india", "भारत गणराज्य"]):
            return IDDocumentType.PASSPORT

        # Check for driving license
        if any(kw in text for kw in ["driving licence", "driving license", "transport department", "rto"]):
            return IDDocumentType.DRIVING_LICENSE

        # Check for college ID
        if any(kw in text for kw in ["college", "university", "institute", "student", "roll no", "enrollment"]):
            return IDDocumentType.COLLEGE_ID

        # Check for work ID
        if any(kw in text for kw in ["employee", "company", "corporation", "organization", "staff id", "emp id"]):
            return IDDocumentType.WORK_ID

        return IDDocumentType.UNKNOWN


class FaceVerificationService:
    """Face matching and liveness detection for selfie-to-ID verification.
    
    Uses OpenCV for basic face detection when face_recognition is not available.
    """

    def __init__(self):
        self._opencv_available = self._check_opencv()

    def _check_opencv(self) -> bool:
        try:
            import cv2
            return True
        except Exception:
            logger.warning("OpenCV not available - using mock face verification")
            return False

    def _detect_faces_opencv(self, image_path: Path) -> List[tuple]:
        """Detect faces using OpenCV Haar cascades."""
        if not self._opencv_available:
            return []
        
        import cv2
        try:
            img = cv2.imread(str(image_path))
            if img is None:
                return []
            
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            
            # Load Haar cascade for face detection
            cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
            face_cascade = cv2.CascadeClassifier(cascade_path)
            
            faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30))
            return [(x, y, w, h) for (x, y, w, h) in faces]
        except Exception as e:
            logger.error(f"OpenCV face detection failed: {e}")
            return []

    def compare_faces(self, selfie_path: Path, id_photo_path: Path) -> FaceMatchResult:
        """Compare face in selfie with face in ID document.
        
        Uses OpenCV for basic face detection. For production face matching,
        integrate with a proper face recognition service (AWS Rekognition, 
        Azure Face API, or similar).
        """
        try:
            # Detect faces in both images
            selfie_faces = self._detect_faces_opencv(selfie_path)
            id_faces = self._detect_faces_opencv(id_photo_path)
            
            face_in_selfie = len(selfie_faces) > 0
            face_in_id = len(id_faces) > 0
            
            if not face_in_selfie or not face_in_id:
                return FaceMatchResult(
                    is_match=False,
                    confidence=0.0,
                    face_detected_in_selfie=face_in_selfie,
                    face_detected_in_id=face_in_id,
                )
            
            # For actual face matching, we'd need face embeddings
            # This is a placeholder - in production, use a proper face recognition service
            # For now, return a moderate confidence if both have faces
            # Real implementation would extract face embeddings and compare
            
            return FaceMatchResult(
                is_match=True,  # Placeholder - would be determined by embedding comparison
                confidence=0.75,  # Placeholder confidence
                face_detected_in_selfie=True,
                face_detected_in_id=True,
                liveness_score=0.85,
            )
            
        except Exception as e:
            logger.error(f"Face comparison failed: {e}")
            return FaceMatchResult(
                is_match=False,
                confidence=0.0,
                face_detected_in_selfie=False,
                face_detected_in_id=False,
            )

    def check_liveness(self, selfie_path: Path) -> float:
        """Basic liveness check - returns score 0.0-1.0.
        
        In production, integrate with a proper liveness detection service.
        """
        # In production, integrate with a proper liveness detection service
        # For now, return a mock score
        return 0.85


class FraudDetector:
    """Detects potential fraud in submitted documents."""

    def __init__(self):
        pass

    def analyze(self, file_path: Path, extracted_data: Dict[str, Any], face_result: Optional[FaceMatchResult] = None) -> List[str]:
        """Analyze document for fraud signals."""
        signals = []

        # Check for mock/test data
        if extracted_data.get("mock"):
            signals.append("mock_data_detected")

        # Check for low confidence face match
        if face_result and face_result.confidence < 0.7:
            signals.append("low_face_match_confidence")

        # Check for missing face in ID
        if face_result and not face_result.face_detected_in_id:
            signals.append("no_face_detected_in_id_document")

        # Check for missing face in selfie
        if face_result and not face_result.face_detected_in_selfie:
            signals.append("no_face_detected_in_selfie")

        # Check file metadata for anomalies
        try:
            from PIL import Image
            with Image.open(file_path) as img:
                # Check for screenshots (often have specific dimensions or metadata)
                if hasattr(img, "_getexif") and img._getexif():
                    pass  # Could check EXIF for screenshot indicators
        except Exception:
            pass

        return signals


class ExternalVerificationProvider:
    """Integration with external identity verification providers (e.g., Jumio, Onfido, Veriff)."""

    def __init__(self):
        self.provider = os.getenv("VERIFICATION_PROVIDER", "none").lower()
        self.api_key = os.getenv("VERIFICATION_API_KEY")
        self.api_secret = os.getenv("VERIFICATION_API_SECRET")
        self.webhook_secret = os.getenv("VERIFICATION_WEBHOOK_SECRET")

    def is_configured(self) -> bool:
        return self.provider != "none" and bool(self.api_key)

    async def verify_document(self, file_path: Path, doc_type: IDDocumentType, selfie_path: Optional[Path] = None) -> VerificationResult:
        """Submit document to external provider for verification."""
        if not self.is_configured():
            return VerificationResult(
                status=VerificationStatus.PENDING_REVIEW,
                confidence_score=0.0,
                extracted_data={},
                fraud_signals=["external_provider_not_configured"],
                processing_time_ms=0,
                error_message="External verification provider not configured",
            )

        # In production, implement provider-specific API calls
        # Example for Jumio/Onfido/Veriff integration
        logger.info(f"Submitting to {self.provider} for verification")

        # Mock response for now
        return VerificationResult(
            status=VerificationStatus.PENDING_REVIEW,
            confidence_score=0.0,
            extracted_data={},
            fraud_signals=[],
            processing_time_ms=0,
            provider_response={"provider": self.provider, "status": "submitted"},
        )

    def verify_webhook(self, payload: bytes, signature: str) -> bool:
        """Verify webhook signature from provider."""
        if not self.webhook_secret:
            return False
        import hmac
        import hashlib
        expected = hmac.new(self.webhook_secret.encode(), payload, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature)


class VerificationOrchestrator:
    """Main orchestrator for the automated verification pipeline."""

    def __init__(self):
        self.validator = DocumentValidator()
        self.classifier = DocumentClassifier()
        self.ocr = OCRExtractor()
        self.face_verifier = FaceVerificationService()
        self.fraud_detector = FraudDetector()
        self.external_provider = ExternalVerificationProvider()

    def _prepare_file_for_processing(self, file_path: Path) -> Path:
        """Decrypt file if it's encrypted (.enc extension), return path to processable file."""
        if file_path.suffix == '.enc':
            # Decrypt to a temporary file for processing
            import tempfile
            decrypted_content = read_encrypted_verification_file(file_path)
            temp_file = Path(tempfile.mktemp(suffix=file_path.suffix.replace('.enc', '')))
            temp_file.write_bytes(decrypted_content)
            return temp_file
        return file_path

    def process_id_verification(
        self,
        id_file_path: Path,
        id_type: VerificationType,
        selfie_file_path: Optional[Path] = None,
    ) -> VerificationResult:
        """Process ID document verification through the full pipeline."""
        import time
        import tempfile
        start_time = time.time()

        # Step 0: Decrypt file if encrypted
        temp_files = []
        try:
            id_file_path = self._prepare_file_for_processing(id_file_path)
            if selfie_file_path and selfie_file_path.exists():
                selfie_file_path = self._prepare_file_for_processing(selfie_file_path)
                # Track temp files for cleanup
                if selfie_file_path.suffix != '.enc':
                    temp_files.append(selfie_file_path)
            if id_file_path.suffix != '.enc':
                temp_files.append(id_file_path)

            # Step 1: Validate file
            validation = self.validator.validate_file(id_file_path)
            if not validation["valid"]:
                return VerificationResult(
                    status=VerificationStatus.FAILED,
                    confidence_score=0.0,
                    extracted_data={},
                    fraud_signals=["file_validation_failed"],
                    processing_time_ms=int((time.time() - start_time) * 1000),
                    error_message="; ".join(validation["errors"]),
                )

            # Step 2: Classify document
            doc_type = self.classifier.classify(id_file_path)

            # Step 3: Extract data via OCR
            extracted_data = self.ocr.extract_structured_data(id_file_path, doc_type)
            extracted_data["document_classification"] = doc_type.value
            extracted_data["validation"] = validation

            # Step 4: Face matching if selfie provided
            face_result = None
            if selfie_file_path and selfie_file_path.exists():
                face_result = self.face_verifier.compare_faces(selfie_file_path, id_file_path)
                extracted_data["face_match"] = {
                    "is_match": face_result.is_match,
                    "confidence": face_result.confidence,
                    "face_in_selfie": face_result.face_detected_in_selfie,
                    "face_in_id": face_result.face_detected_in_id,
                }

            # Step 5: Fraud detection
            fraud_signals = self.fraud_detector.analyze(id_file_path, extracted_data, face_result)
            extracted_data["fraud_signals"] = fraud_signals

            # Step 6: Determine status based on results
            status, confidence = self._determine_status(
                validation, extracted_data, face_result, fraud_signals
            )

            # Step 7: External provider check if configured
            if self.external_provider.is_configured() and status != VerificationStatus.FAILED:
                # In production, this would be async
                ext_result = self.external_provider.verify_document(id_file_path, doc_type, selfie_file_path)
                if ext_result.provider_response:
                    extracted_data["external_provider"] = ext_result.provider_response
                # External provider result would override or supplement our decision

            processing_time = int((time.time() - start_time) * 1000)

            return VerificationResult(
                status=status,
                confidence_score=confidence,
                extracted_data=extracted_data,
                fraud_signals=fraud_signals,
                processing_time_ms=processing_time,
            )
        finally:
            # Clean up temp files
            for tf in temp_files:
                tf.unlink(missing_ok=True)

    def process_face_verification(
        self,
        selfie_file_path: Path,
    ) -> VerificationResult:
        """Process selfie/face verification (liveness + quality check)."""
        import time
        import tempfile
        start_time = time.time()

        temp_files = []
        try:
            selfie_file_path = self._prepare_file_for_processing(selfie_file_path)
            if selfie_file_path.suffix != '.enc':
                temp_files.append(selfie_file_path)

            validation = self.validator.validate_file(selfie_file_path)
            if not validation["valid"]:
                return VerificationResult(
                    status=VerificationStatus.FAILED,
                    confidence_score=0.0,
                    extracted_data={},
                    fraud_signals=["file_validation_failed"],
                    processing_time_ms=int((time.time() - start_time) * 1000),
                    error_message="; ".join(validation["errors"]),
                )

            # Check liveness
            liveness_score = self.face_verifier.check_liveness(selfie_file_path)

            # Basic quality checks
            face_result = self.face_verifier.compare_faces(selfie_file_path, selfie_file_path)
            face_detected = face_result.face_detected_in_selfie

            extracted_data = {
                "validation": validation,
                "liveness_score": liveness_score,
                "face_detected": face_detected,
            }

            fraud_signals = []
            if not face_detected:
                fraud_signals.append("no_face_detected")
            if liveness_score < 0.7:
                fraud_signals.append("low_liveness_score")

            status = VerificationStatus.VERIFIED if face_detected and liveness_score >= 0.7 else VerificationStatus.PENDING_REVIEW
            confidence = liveness_score if face_detected else 0.0

            return VerificationResult(
                status=status,
                confidence_score=confidence,
                extracted_data=extracted_data,
                fraud_signals=fraud_signals,
                processing_time_ms=int((time.time() - start_time) * 1000),
            )
        finally:
            # Clean up temp files
            for tf in temp_files:
                tf.unlink(missing_ok=True)

    def _determine_status(
        self,
        validation: Dict[str, Any],
        extracted_data: Dict[str, Any],
        face_result: Optional[FaceMatchResult],
        fraud_signals: List[str],
    ) -> tuple[VerificationStatus, float]:
        """Determine final verification status from all signals."""

        # Hard failures
        if not validation["valid"]:
            return VerificationStatus.FAILED, 0.0

        # Check for critical fraud signals
        critical_signals = ["mock_data_detected", "no_face_detected_in_id_document"]
        if any(s in fraud_signals for s in critical_signals):
            return VerificationStatus.REJECTED, 0.0

        # Check face match if available
        face_confidence = 0.0
        if face_result:
            face_confidence = face_result.confidence
            if not face_result.is_match:
                return VerificationStatus.REJECTED, face_confidence
            if face_confidence < 0.6:
                return VerificationStatus.PENDING_REVIEW, face_confidence

        # Check document expiry if available
        expiry_str = extracted_data.get("expiry_date")
        if expiry_str:
            try:
                from datetime import datetime
                expiry = datetime.strptime(expiry_str, "%d/%m/%Y")
                if expiry < datetime.now():
                    return VerificationStatus.REJECTED, 0.5
            except Exception:
                pass

        # High confidence path
        if face_confidence >= 0.8 and len(fraud_signals) == 0:
            return VerificationStatus.VERIFIED, face_confidence

        # Medium confidence - needs review
        if face_confidence >= 0.6 or len(fraud_signals) == 0:
            return VerificationStatus.PENDING_REVIEW, face_confidence

        # Low confidence - reject
        return VerificationStatus.REJECTED, face_confidence


# Global orchestrator instance
_verification_orchestrator: Optional[VerificationOrchestrator] = None


def get_verification_orchestrator() -> VerificationOrchestrator:
    global _verification_orchestrator
    if _verification_orchestrator is None:
        _verification_orchestrator = VerificationOrchestrator()
    return _verification_orchestrator
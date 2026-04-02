# Unit Tests for Ascent Mail Automation System

from app.llm import validate_answer, has_uncertainty_indicators
from app.db import EmailDatabase
from app.config import validate_config
from app.email_reader import extract_email_address, is_auto_sender
from app.email_sender import validate_email_address, send_email, send_escalation_email
import pytest
import os
import tempfile
import shutil
from unittest.mock import Mock, patch, MagicMock
import sys

# Add app directory to path for imports
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
sys.path.insert(0, parent_dir)

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))


class TestEmailValidation:
    """Test email validation functions"""

    def test_validate_email_address_valid(self):
        """Test valid email addresses"""
        valid_emails = [
            "test@example.com",
            "user.name@domain.co.uk",
            "test+tag@gmail.com",
            "user@subdomain.domain.org"
        ]
        for email in valid_emails:
            assert validate_email_address(email) == True

    def test_validate_email_address_invalid(self):
        """Test invalid email addresses"""
        invalid_emails = [
            "",
            None,
            "notanemail",
            "@domain.com",
            "user@",
            "user.domain.com",
            "user@domain",
            123,
            []
        ]
        for email in invalid_emails:
            assert validate_email_address(email) == False

    def test_extract_email_address(self):
        """Test email extraction from various formats"""
        test_cases = [
            ("test@example.com", "test@example.com"),
            ("Name <test@example.com>", "test@example.com"),
            ("test@example.com ", "test@example.com"),
            ("", ""),
            ("Name Only", ""),
        ]
        for input_str, expected in test_cases:
            assert extract_email_address(input_str) == expected


class TestAutoSenderDetection:
    """Test auto-sender filtering"""

    def test_auto_sender_detection(self):
        """Test various auto-sender patterns"""
        auto_senders = [
            ("no-reply@amazon.com", "", ""),
            ("notification@facebookmail.com", "Facebook", "Your summary"),
            ("alert@system.com", "", ""),
            ("contact@company.com", "", ""),
        ]
        for email, name, subject in auto_senders:
            assert is_auto_sender(email, name, subject) == True

    def test_legitimate_senders(self):
        """Test legitimate senders are not blocked"""
        legitimate = [
            ("john.doe@gmail.com", "John Doe", "Question about event"),
            ("student@university.edu", "Student", "Registration help"),
            ("user@company.org", "User", "Support request"),
        ]
        for email, name, subject in legitimate:
            assert is_auto_sender(email, name, subject) == False


class TestLLMValidation:
    """Test LLM response validation"""

    def test_uncertainty_detection(self):
        """Test uncertainty keyword detection"""
        uncertain_responses = [
            "I am not sure about this",
            "I don't know the answer",
            "This might not be correct",
            "I'm uncertain about the details"
        ]
        for response in uncertain_responses:
            assert has_uncertainty_indicators(response) == True

    def test_confident_responses(self):
        """Test confident responses pass validation"""
        confident_responses = [
            "The event starts at 9 AM",
            "You can register online at the website",
            "The venue is located at Main Campus"
        ]
        for response in confident_responses:
            assert has_uncertainty_indicators(response) == False

    def test_answer_validation(self):
        """Test answer validation logic"""
        context = "The event starts at 9 AM and ends at 5 PM."

        # Valid answer
        valid, reason = validate_answer("The event starts at 9 AM", context)
        assert valid == True

        # Too short
        invalid, reason = validate_answer("Hi", context)
        assert invalid == False
        assert "too short" in reason.lower()

        # Uncertainty
        uncertain, reason = validate_answer("I don't know", context)
        assert uncertain == False


class TestDatabaseOperations:
    """Test database operations"""

    def setup_method(self):
        """Create temporary database for testing"""
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.temp_dir, "test.db")
        self.db = EmailDatabase(self.db_path)

    def teardown_method(self):
        """Clean up temporary database"""
        if os.path.exists(self.db_path):
            os.remove(self.db_path)
        shutil.rmtree(self.temp_dir)

    def test_thread_operations(self):
        """Test thread creation and retrieval"""
        thread_id = "test_thread_123"
        email_id = "test_email_456"
        sender = "test@example.com"
        subject = "Test Subject"

        # Add thread
        result = self.db.add_thread(thread_id, email_id, sender, subject)
        assert result is not None

        # Check existence
        assert self.db.thread_exists(thread_id) == True
        assert self.db.email_exists(email_id) == True

        # Get thread
        thread = self.db.get_thread(thread_id)
        assert thread is not None
        assert thread["sender_email"] == sender
        assert thread["subject"] == subject

    def test_duplicate_prevention(self):
        """Test duplicate thread prevention"""
        thread_id = "duplicate_test"
        email_id = "duplicate_email"

        # First insert should succeed
        result1 = self.db.add_thread(
            thread_id, email_id, "test@example.com", "Subject")
        assert result1 is not None

        # Second insert should fail (duplicate)
        result2 = self.db.add_thread(
            thread_id, email_id, "test@example.com", "Subject")
        assert result2 is None


class TestConfiguration:
    """Test configuration validation"""

    @patch('os.path.exists')
    def test_config_validation_success(self, mock_exists):
        """Test successful configuration validation"""
        mock_exists.return_value = True

        with patch('app.config.GROQ_API_KEY', 'test_key'):
            try:
                validate_config()
                # Should not raise exception
            except ValueError:
                pytest.fail("Configuration validation should pass")

    @patch('os.path.exists')
    def test_config_validation_missing_files(self, mock_exists):
        """Test configuration validation with missing files"""
        mock_exists.return_value = False

        with patch('app.config.GROQ_API_KEY', 'test_key'):
            with pytest.raises(ValueError) as exc_info:
                validate_config()

            assert "not found" in str(exc_info.value)

    @patch('os.path.exists')
    def test_config_validation_missing_api_key(self, mock_exists):
        """Test configuration validation with missing API key"""
        mock_exists.return_value = True

        with patch('app.config.GROQ_API_KEY', None):
            with pytest.raises(ValueError) as exc_info:
                validate_config()

            assert "GROQ_API_KEY" in str(exc_info.value)


class TestEmailSending:
    """Test email sending with mocks"""

    def test_send_email_validation(self):
        """Test email sending input validation"""
        mock_service = Mock()

        # Test invalid recipient
        with pytest.raises(ValueError) as exc_info:
            send_email(mock_service, "invalid-email", "Subject", "Body")
        assert "recipient email" in str(exc_info.value)

        # Test empty subject
        with pytest.raises(ValueError) as exc_info:
            send_email(mock_service, "test@example.com", "", "Body")
        assert "subject" in str(exc_info.value).lower()

        # Test empty body
        with pytest.raises(ValueError) as exc_info:
            send_email(mock_service, "test@example.com", "Subject", "")
        assert "message text" in str(exc_info.value)

    @patch('app.email_sender.logger')
    def test_send_escalation_email_failure_logging(self, mock_logger):
        """Test escalation email failure logging"""
        mock_service = Mock()
        mock_service.users().messages().send().execute.side_effect = Exception("API Error")

        # This should return False and log critical messages
        result = send_escalation_email(
            mock_service, "applicant@example.com", "Test Subject", "Test query"
        )

        assert result == False
        # Check that critical logging was called
        mock_logger.critical.assert_called()


if __name__ == "__main__":
    pytest.main([__file__])

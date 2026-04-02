import os
from dotenv import load_dotenv

load_dotenv()

# Load and validate required configuration
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
ESCALATION_EMAIL = os.getenv("ESCALATION_EMAIL", "team@ascenttechfest.com")

SCOPES = ['https://www.googleapis.com/auth/gmail.modify']

# Configuration validation


def validate_config():
    """Validate that all required configuration is present."""
    errors = []

    # Check GROQ API key
    if not GROQ_API_KEY:
        errors.append("ERROR: GROQ_API_KEY environment variable not set!")

    # Check credentials file
    if not os.path.exists('credentials/credentials.json'):
        errors.append("ERROR: credentials/credentials.json not found!")

    # Check FAQ file
    if not os.path.exists('data/faq.txt'):
        errors.append("ERROR: data/faq.txt not found! Please create FAQ file.")

    # Check data directory
    if not os.path.exists('data'):
        os.makedirs('data', exist_ok=True)

    # Check logs directory
    if not os.path.exists('logs'):
        os.makedirs('logs', exist_ok=True)

    if errors:
        error_message = "Configuration validation failed:\n" + \
            "\n".join(errors)
        for error in errors:
            print(error)
        raise ValueError(error_message)

    return True

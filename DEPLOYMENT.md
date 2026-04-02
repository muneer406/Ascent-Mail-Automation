# 🚀 Deployment Guide - Ascent Mail Automation

Comprehensive guide to deploy the system to production.

## 📋 Pre-Deployment Checklist

- [ ] FAQ data finalized in `data/faq.txt`
- [ ] Gmail credentials obtained and saved
- [ ] GROQ API key obtained
- [ ] `.env` file created with API keys
- [ ] Database initialized (`data/emails.db`)
- [ ] Team email configured in `.env`

## 🖥️ Option 1: VPS Deployment (DigitalOcean / AWS / Linode)

### Prerequisites

- Ubuntu 20.04+ server
- SSH access
- Python 3.11+
- 512MB+ RAM, 1GB storage

### Step-by-Step

**1. Connect to VPS**

```bash
ssh root@your_vps_ip
```

**2. Install system dependencies**

```bash
apt update && apt upgrade -y
apt install -y python3.11 python3-pip git vim
```

**3. Clone repository**

```bash
cd /opt
git clone <your-repo-url> ascent-mail
cd ascent-mail
```

**4. Create and activate virtual environment**

```bash
python3.11 -m venv venv
source venv/bin/activate
```

**5. Install Python dependencies**

```bash
pip install -r requirements.txt
```

**6. Setup credentials**

```bash
# Copy credentials.json (from your local machine)
scp credentials/credentials.json your-vps:/opt/ascent-mail/credentials/

# Create .env
nano .env
```

Add to `.env`:

```
GROQ_API_KEY=your_key_here
```

**7. Create systemd service**

```bash
sudo nano /etc/systemd/system/ascent-mail.service
```

Content:

```ini
[Unit]
Description=Ascent Mail Automation System
After=network.target
StartLimitIntervalSec=0

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/opt/ascent-mail
ExecStart=/opt/ascent-mail/venv/bin/python -m app.main
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal
Environment="PATH=/opt/ascent-mail/venv/bin"

[Install]
WantedBy=multi-user.target
```

**8. Enable and start service**

```bash
sudo systemctl daemon-reload
sudo systemctl enable ascent-mail
sudo systemctl start ascent-mail
```

**9. Verify it's running**

```bash
sudo systemctl status ascent-mail
sudo journalctl -u ascent-mail -f
```

### Maintenance

**View logs**

```bash
sudo journalctl -u ascent-mail -n 100 -f
tail -f logs/ascent_*.log
```

**Restart service**

```bash
sudo systemctl restart ascent-mail
```

**Stop service**

```bash
sudo systemctl stop ascent-mail
```

**Check database**

```bash
sqlite3 data/emails.db ".tables"
```

---

## 🐳 Option 2: Docker Deployment

### Build Docker Image

**1. Create Dockerfile**

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc g++ \
    && rm -rf /var/lib/apt/lists/*

# Copy and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create directories
RUN mkdir -p logs data/embeddings credentials

# Run application
CMD ["python", "-m", "app.main"]
```

**2. Create .dockerignore**

```
__pycache__
*.pyc
venv/
.git
.env
token.pickle
data/emails.db*
logs/
.gitignore
```

**3. Build and push image**

```bash
docker build -t ascent-mail:latest .
docker tag ascent-mail:latest your-docker-registry/ascent-mail:latest
docker push your-docker-registry/ascent-mail:latest
```

### Deploy with Docker Compose

**docker-compose.yml**

```yaml
version: "3.8"

services:
  ascent-mail:
    image: your-docker-registry/ascent-mail:latest
    container_name: ascent-mail
    restart: always
    volumes:
      - ./data:/app/data
      - ./logs:/app/logs
      - ./credentials:/app/credentials
    environment:
      - GROQ_API_KEY=${GROQ_API_KEY}
    ports:
      - "8080:8080" # For future web dashboard
    networks:
      - ascent

networks:
  ascent:
    driver: bridge
```

**Deploy**

```bash
docker-compose up -d
docker-compose logs -f
```

---

## ☁️ Option 3: Cloud Functions (Serverless)

### Google Cloud Functions (Recommended for Gmail)

**1. Setup Google Cloud Project**

```bash
gcloud config set project ascent-mail-automation
gcloud functions deploy ascent-mail \
  --runtime python311 \
  --trigger-topic gmail-emails \
  --entry-point process_email
```

**2. main.py for Cloud Functions**

```python
def process_email(event, context):
    from app.main import MailAutomationSystem

    system = MailAutomationSystem()
    system.authenticate()
    system.load_faq()

    # Process single email from event
    emails = system.service.users().messages().list().execute()
    for email in emails.get('messages', []):
        system.process_single_email(email)
```

### AWS Lambda

Similar setup with Lambda + SQS + Gmail API

---

## 🔄 Continuous Integration/Deployment

### GitHub Actions

**.github/workflows/deploy.yml**

```yaml
name: Deploy to VPS

on:
  push:
    branches: [main]

jobs:
  deploy:
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v2

      - name: Deploy to VPS
        uses: appleboy/ssh-action@master
        with:
          host: ${{ secrets.VPS_HOST }}
          username: ${{ secrets.VPS_USER }}
          key: ${{ secrets.VPS_KEY }}
          script: |
            cd /opt/ascent-mail
            git pull origin main
            source venv/bin/activate
            pip install -r requirements.txt
            sudo systemctl restart ascent-mail
```

---

## 📊 Monitoring & Alerting

### Setup Monitoring

**Monitor CPU/Memory (VPS)**

```bash
apt install -y htop
htop
```

**Monitor Service Status**

```bash
watch -n 5 'systemctl status ascent-mail'
```

**Setup Email Alerts (Uptime Robot)**

1. Go to [uptimerobot.com](https://uptimerobot.com)
2. Add notification endpoint
3. Set check frequency to 5 minutes

### Database Backups

**Automated backup script**

```bash
#!/bin/bash
# backup.sh
BACKUP_DIR="/backups/ascent-mail"
mkdir -p $BACKUP_DIR

sqlite3 /opt/ascent-mail/data/emails.db ".backup $BACKUP_DIR/emails_$(date +%Y%m%d_%H%M%S).db"

# Keep only last 30 days
find $BACKUP_DIR -name "*.db" -mtime +30 -delete
```

Schedule with cron:

```bash
crontab -e
# Add: 0 2 * * * /opt/ascent-mail/backup.sh
```

---

## 🔐 Security Best Practices

### 1. Environment Variables

- Never commit `.env` file
- Use secret management (AWS Secrets, HashiCorp Vault)
- Rotate API keys quarterly

### 2. Database Security

- Enable SQLite encryption (SQLCipher)
- Regular backups off-server
- Restrict file permissions

### 3. API Rate Limiting

- Implement request throttling
- Monitor Gmail API quota
- Consider upgrading Gmail workspace plan

### 4. Server Hardening

```bash
# Enable firewall
sudo ufw enable
sudo ufw allow ssh
sudo ufw allow 22/tcp

# SSH key-only authentication
sudo nano /etc/ssh/sshd_config
# Set: PasswordAuthentication no
```

### 5. HTTPS (if web dashboard added)

```bash
sudo apt install certbot python3-certbot-nginx
sudo certbot certonly --standalone -d yourdomain.com
```

---

## 📈 Performance Optimization

### 1. Email Check Frequency

- Balance between responsiveness and Gmail API quota
- Recommended: 30-60 seconds
- During peak: 15 seconds

### 2. FAQ Embeddings Cache

```python
# Cache embeddings after first load
import pickle

embeddings = model.encode(chunks)
with open('embeddings_cache.pkl', 'wb') as f:
    pickle.dump(embeddings, f)
```

### 3. Database Indexing

Already configured in `app/db.py` for optimal query performance.

### 4. Async Processing (Future)

```bash
pip install celery redis
# Run: celery -A app.tasks worker
```

---

## 🧪 Testing Before Production

### 1. Unit Tests

```bash
python -m pytest app/tests/
```

### 2. Integration Tests

```python
# Send test email to your account
# Verify system processes and responds correctly
```

### 3. Load Testing

```bash
# Simulate 100 emails
python -c "
from app.db import EmailDatabase
db = EmailDatabase()
for i in range(100):
    db.add_thread(f'test-{i}', f'email-{i}', 'test@example.com', 'Test')
"
```

### 4. Disaster Recovery

- Test database restore
- Verify credential refresh
- Check logs are accessible

---

## 🚨 Troubleshooting Production Issues

### System won't start

```bash
# Check logs
systemctl status ascent-mail
journalctl -u ascent-mail -n 50

# Verify Python environment
source /opt/ascent-mail/venv/bin/activate
python -c "import app.main"
```

### Gmail API rate limiting

```bash
# Increase check interval
# Edit main.py: system.run_loop(check_interval=60)
```

### Database corruption

```bash
# Restore from backup
cp /backups/ascent-mail/emails_20260315_120000.db /opt/ascent-mail/data/emails.db
sudo systemctl restart ascent-mail
```

### Memory leak

```bash
# Restart service weekly
0 0 * * 0 sudo systemctl restart ascent-mail
```

---

## 📞 Production Support Contacts

- **Gmail API Support**: [https://issuetracker.google.com/issues?q=componentid:187172](Gmail Issues)
- **Groq Support**: [support@groq.com](mailto:support@groq.com)
- **Server Monitoring**: Set up your alert email here

---

## ✅ Post-Deployment Checklist

- [ ] Service running and responding to emails
- [ ] Logs being written correctly
- [ ] Database storing records
- [ ] Escalations being sent to team
- [ ] Backups scheduled and verified
- [ ] Monitoring alerts configured
- [ ] Team trained on escalation process
- [ ] FAQ tested with multiple queries
- [ ] Response times acceptable
- [ ] No errors in first 24 hours

---

**Last Updated**: March 2026  
**Maintained By**: Ascent Team  
**Version**: 1.0.0

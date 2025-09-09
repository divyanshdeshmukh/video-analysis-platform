# 🚀 Complete Deployment Guide

## Phase 1: Prepare Your Code Repository

### 1. Create GitHub Repository
```bash
# In your project directory
git init
git add .
git commit -m "Initial commit - Video Analysis Platform"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/video-analysis-platform.git
git push -u origin main
```

### 2. Update Repository URL
Edit `deployment/deploy-ec2.sh` line 13:
```bash
REPO_URL="https://github.com/YOUR-USERNAME/video-analysis-platform.git"
```

## Phase 2: AWS Services Setup

### 1. Create AWS Account & Setup CLI
```bash
# Install AWS CLI
curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o "awscliv2.zip"
unzip awscliv2.zip
sudo ./aws/install

# Configure AWS CLI
aws configure
# Enter: Access Key, Secret Key, Region (us-east-1), Output format (json)
```

### 2. Create RDS PostgreSQL Database
**Via AWS Console:**
1. Go to AWS RDS → Create Database
2. Choose **PostgreSQL**
3. Template: **Free tier** (for testing)
4. Settings:
   - DB identifier: `video-analysis-db`
   - Master username: `postgres`
   - Master password: `YourSecurePassword123!`
5. Instance: **db.t3.micro**
6. Storage: **20 GB**
7. Connectivity: **Public access: Yes**
8. Create database

**Save the endpoint:** `video-analysis-db.abc123.us-east-1.rds.amazonaws.com`

### 3. Create ElastiCache Redis (Optional)
**Via AWS Console:**
1. Go to ElastiCache → Create
2. Choose **Redis**
3. Name: `video-analysis-redis`
4. Node type: **cache.t3.micro**
5. Create cluster

**Save the endpoint:** `video-analysis-redis.abc123.cache.amazonaws.com`

### 4. Create S3 Bucket
```bash
aws s3 mb s3://your-video-analysis-bucket --region us-east-1
```

## Phase 3: Launch EC2 Instance

### 1. Create EC2 Instance
**Via AWS Console:**
1. Go to EC2 → Launch Instance
2. Name: `video-analysis-server`
3. AMI: **Ubuntu Server 22.04 LTS**
4. Instance type: **t3.medium** (recommended) or **t2.micro** (free tier)
5. Key pair: Create new or use existing
6. Security group: Create new with rules:
   - SSH (22) from your IP
   - HTTP (80) from anywhere
   - HTTPS (443) from anywhere
7. Storage: **20 GB GP3**
8. Launch instance

### 2. Configure Security Groups
**RDS Security Group:**
- Add inbound rule: PostgreSQL (5432) from EC2 security group

**ElastiCache Security Group:**
- Add inbound rule: Redis (6379) from EC2 security group

## Phase 4: Deploy Application

### 1. Connect to EC2
```bash
ssh -i your-key.pem ubuntu@your-ec2-public-ip
```

### 2. Clone and Deploy
```bash
# Clone your repository
git clone https://github.com/YOUR-USERNAME/video-analysis-platform.git
cd video-analysis-platform

# Make deployment script executable
chmod +x deployment/deploy-ec2.sh

# Run deployment script
./deployment/deploy-ec2.sh
```

### 3. Configure Environment Variables
```bash
# Edit environment file
cd /opt/video-analysis/backend
sudo nano .env
```

**Update these values:**
```env
# Django Configuration
DJANGO_SECRET_KEY=your-long-random-secret-key-here
DEBUG=False
ALLOWED_HOSTS=your-ec2-public-ip,your-domain.com

# Database Configuration - AWS RDS
DB_NAME=video_analysis
DB_USER=postgres
DB_PASSWORD=YourSecurePassword123!
DB_HOST=video-analysis-db.abc123.us-east-1.rds.amazonaws.com
DB_PORT=5432
DB_SSL_MODE=require

# Redis Configuration - AWS ElastiCache (or use local)
REDIS_URL=redis://video-analysis-redis.abc123.cache.amazonaws.com:6379/0
# OR for local Redis:
# REDIS_URL=redis://localhost:6379/0

# AWS S3 Configuration
AWS_ACCESS_KEY_ID=your-aws-access-key
AWS_SECRET_ACCESS_KEY=your-aws-secret-access-key
AWS_S3_REGION_NAME=us-east-1
AWS_STORAGE_BUCKET_NAME=your-video-analysis-bucket

# AI Service Configuration
ANTHROPIC_API_KEY=your-anthropic-api-key
OPENAI_API_KEY=your-openai-api-key
```

### 4. Initialize Database
```bash
# Activate virtual environment
source /opt/video-analysis/venv/bin/activate

# Go to Django project
cd /opt/video-analysis/backend/video_analysis

# Test database connection
python manage.py dbshell
# If connected successfully, type \q to exit

# Run migrations
python manage.py migrate

# Create extensions for PostgreSQL
echo "CREATE EXTENSION IF NOT EXISTS vector;" | python manage.py dbshell

# Create superuser
python manage.py createsuperuser

# Collect static files
python manage.py collectstatic --noinput
```

### 5. Start Services
```bash
# Restart all services
sudo systemctl restart django celery celery-beat nginx

# Check status
sudo systemctl status django
sudo systemctl status celery
sudo systemctl status nginx

# Check Next.js
pm2 status
pm2 logs nextjs-app
```

## Phase 5: Domain & SSL Setup (Optional)

### 1. Point Domain to EC2
- Update your domain's A record to point to EC2 public IP

### 2. Install SSL Certificate
```bash
# Install certbot
sudo apt install certbot python3-certbot-nginx

# Get SSL certificate
sudo certbot --nginx -d your-domain.com

# Update nginx config
sudo nano /etc/nginx/sites-available/video-analysis.conf
# Replace "your-domain.com" with your actual domain

# Restart nginx
sudo systemctl restart nginx
```

## Phase 6: Testing & Verification

### 1. Test Application
- **Frontend:** `http://your-ec2-ip` or `https://your-domain.com`
- **API:** `http://your-ec2-ip/api/` 
- **Admin:** `http://your-ec2-ip/admin/`

### 2. Test File Upload
- Upload a test video through the frontend
- Check if it appears in S3 bucket

### 3. Monitor Logs
```bash
# Django logs
sudo journalctl -u django -f

# Celery logs
sudo journalctl -u celery -f

# Nginx logs
sudo tail -f /var/log/nginx/access.log
sudo tail -f /var/log/nginx/error.log

# Next.js logs
pm2 logs nextjs-app
```

## 📋 Troubleshooting Checklist

### If Services Won't Start:
```bash
# Check service status
sudo systemctl status django
sudo systemctl status celery
sudo systemctl status nginx

# Check logs
sudo journalctl -u django -n 50
sudo journalctl -u celery -n 50

# Test configurations
nginx -t
python /opt/video-analysis/backend/video_analysis/manage.py check
```

### Common Issues:
1. **Database connection failed:** Check RDS security group and .env file
2. **Static files not loading:** Run `python manage.py collectstatic`
3. **Permission errors:** Check file ownership with `sudo chown -R www-data:www-data /opt/video-analysis`
4. **Port conflicts:** Check if ports 80, 443, 3000, 8000 are available

## 🎉 Success Indicators
- ✅ All systemctl services show "active (running)"
- ✅ Frontend loads at your domain/IP
- ✅ API endpoints respond at `/api/`
- ✅ Admin panel accessible at `/admin/`
- ✅ File uploads work and appear in S3
- ✅ SSL certificate is valid (if configured)

## 💰 Cost Optimization
After testing, consider:
- Stop unused services
- Use scheduled scaling for EC2
- Enable S3 lifecycle policies
- Monitor AWS billing dashboard
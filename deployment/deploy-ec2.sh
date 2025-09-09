#!/bin/bash

# Video Analysis Platform - EC2 Deployment Script
# Run this script on your EC2 instance as root or with sudo

set -e

echo "🚀 Starting Video Analysis Platform deployment on EC2..."

# Configuration
PROJECT_DIR="/opt/video-analysis"
REPO_URL="https://github.com/your-username/video-analysis-platform.git"
PYTHON_VERSION="3.11"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

print_status() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if running as root
if [[ $EUID -eq 0 ]]; then
   print_error "This script should not be run as root. Use a sudo user instead."
   exit 1
fi

# Update system
print_status "Updating system packages..."
sudo apt update && sudo apt upgrade -y

# Install system dependencies (PostgreSQL removed - using AWS RDS)
print_status "Installing system dependencies..."
sudo apt install -y \
    python3.11 \
    python3.11-venv \
    python3.11-dev \
    python3-pip \
    postgresql-client \
    nginx \
    git \
    curl \
    wget \
    build-essential \
    libpq-dev \
    libssl-dev \
    libffi-dev \
    libjpeg-dev \
    libpng-dev \
    libavformat-dev \
    libavcodec-dev \
    libavdevice-dev \
    libavutil-dev \
    libswscale-dev \
    libswresample-dev \
    libavfilter-dev \
    pkg-config \
    supervisor

# Install Node.js and npm
print_status "Installing Node.js..."
curl -fsSL https://deb.nodesource.com/setup_18.x | sudo -E bash -
sudo apt-get install -y nodejs

# Create project directory
print_status "Creating project directory..."
sudo mkdir -p $PROJECT_DIR
sudo chown $USER:$USER $PROJECT_DIR

# Clone repository (if not exists)
if [ ! -d "$PROJECT_DIR/.git" ]; then
    print_status "Cloning repository..."
    git clone $REPO_URL $PROJECT_DIR
else
    print_status "Updating repository..."
    cd $PROJECT_DIR
    git pull origin main
fi

cd $PROJECT_DIR

# Backend setup
print_status "Setting up Python backend..."
cd backend

# Create virtual environment
python3.11 -m venv ../venv
source ../venv/bin/activate

# Install Python dependencies
pip install --upgrade pip
pip install -r requirements.txt

# Frontend setup
print_status "Setting up Next.js frontend..."
cd ../frontend-nextjs
npm install
npm run build

# Database setup - Using AWS RDS (no local database needed)
print_status "Database configuration..."
print_warning "Make sure you have configured AWS RDS in your .env file"
print_warning "RDS endpoint should be set in DB_HOST environment variable"

# Create .env file
print_status "Creating environment file..."
cd $PROJECT_DIR/backend
if [ ! -f .env ]; then
    cp .env.example .env
    print_warning "Please edit the .env file with your actual configuration"
    print_warning "Update: DB_PASSWORD, SECRET_KEY, AWS credentials, API keys"
fi

# Run Django migrations
print_status "Running database migrations..."
cd video_analysis
source ../../venv/bin/activate
python manage.py collectstatic --noinput
python manage.py migrate

# Create superuser (optional)
print_status "Creating Django superuser (optional)..."
echo "You can create a superuser now or skip this step"
python manage.py createsuperuser --noinput || print_warning "Superuser creation skipped"

# Setup systemd services
print_status "Setting up systemd services..."
sudo cp $PROJECT_DIR/deployment/systemd/*.service /etc/systemd/system/
sudo systemctl daemon-reload

# Create necessary directories and permissions
sudo mkdir -p /var/run/celery /var/log/celery
sudo chown www-data:www-data /var/run/celery /var/log/celery

# Setup Nginx
print_status "Configuring Nginx..."
sudo cp $PROJECT_DIR/deployment/nginx/video-analysis.conf /etc/nginx/sites-available/
sudo ln -sf /etc/nginx/sites-available/video-analysis.conf /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default

# Test Nginx configuration
sudo nginx -t

# Setup firewall (UFW)
print_status "Configuring firewall..."
sudo ufw --force enable
sudo ufw allow ssh
sudo ufw allow 80
sudo ufw allow 443

# Start services (PostgreSQL and Redis removed - using AWS services)
print_status "Starting services..."
sudo systemctl enable nginx
sudo systemctl start nginx

sudo systemctl enable django celery celery-beat
sudo systemctl start django celery celery-beat

# Create PM2 configuration for Next.js
print_status "Setting up PM2 for Next.js..."
sudo npm install -g pm2

cd $PROJECT_DIR/frontend-nextjs
cat > ecosystem.config.js << EOF
module.exports = {
  apps: [{
    name: 'nextjs-app',
    script: 'npm',
    args: 'start',
    cwd: '$PROJECT_DIR/frontend-nextjs',
    instances: 1,
    exec_mode: 'fork',
    watch: false,
    max_memory_restart: '1G',
    env: {
      NODE_ENV: 'production',
      PORT: 3000
    }
  }]
};
EOF

pm2 start ecosystem.config.js
pm2 save
pm2 startup

# SSL Certificate setup (Let's Encrypt)
print_status "Setting up SSL certificate..."
print_warning "Please install Let's Encrypt SSL certificate:"
print_warning "1. Install certbot: sudo apt install certbot python3-certbot-nginx"
print_warning "2. Get certificate: sudo certbot --nginx -d your-domain.com"
print_warning "3. Update nginx config with your domain name"

# Final status check
print_status "Checking service status..."
sudo systemctl status django --no-pager -l
sudo systemctl status celery --no-pager -l
sudo systemctl status nginx --no-pager -l
pm2 status

print_status "🎉 Deployment completed!"
print_warning "Don't forget to:"
print_warning "1. Update .env file with production values"
print_warning "2. Configure your domain in nginx config"
print_warning "3. Set up SSL certificate"
print_warning "4. Update ALLOWED_HOSTS in Django settings"
print_warning "5. Set DEBUG=False in production"

print_status "Your application should be accessible at:"
print_status "- Frontend: http://your-ec2-ip (port 80)"
print_status "- API: http://your-ec2-ip/api/"
print_status "- Admin: http://your-ec2-ip/admin/"
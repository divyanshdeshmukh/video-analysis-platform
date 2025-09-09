# AWS Services Setup Guide

## 1. AWS RDS (PostgreSQL Database)

### Create RDS Instance:
```bash
# Using AWS CLI
aws rds create-db-instance \
    --db-instance-identifier video-analysis-db \
    --db-instance-class db.t3.micro \
    --engine postgres \
    --engine-version 15.4 \
    --master-username postgres \
    --master-user-password YourSecurePassword123! \
    --allocated-storage 20 \
    --storage-type gp2 \
    --vpc-security-group-ids sg-your-security-group \
    --db-subnet-group-name default \
    --backup-retention-period 7 \
    --storage-encrypted \
    --multi-az \
    --publicly-accessible
```

### Or via AWS Console:
1. Go to RDS → Create database
2. Choose PostgreSQL
3. Template: Free tier (for testing) or Production
4. DB instance identifier: `video-analysis-db`
5. Master username: `postgres`
6. Set strong password
7. Instance class: `db.t3.micro` (free tier) or larger
8. Storage: 20 GB minimum
9. Enable encryption
10. Configure VPC security groups

### Environment Configuration:
```env
DB_HOST=video-analysis-db.123456789012.us-east-1.rds.amazonaws.com
DB_NAME=video_analysis
DB_USER=postgres
DB_PASSWORD=YourSecurePassword123!
DB_PORT=5432
DB_SSL_MODE=require
```

## 2. AWS ElastiCache (Redis)

### Create ElastiCache Cluster:
```bash
# Using AWS CLI
aws elasticache create-cache-cluster \
    --cache-cluster-id video-analysis-redis \
    --cache-node-type cache.t3.micro \
    --engine redis \
    --num-cache-nodes 1 \
    --cache-subnet-group-name default \
    --security-group-ids sg-your-security-group
```

### Or via AWS Console:
1. Go to ElastiCache → Create
2. Choose Redis
3. Cluster name: `video-analysis-redis`
4. Node type: `cache.t3.micro`
5. Number of nodes: 1
6. Configure subnet groups and security groups

### Environment Configuration:
```env
REDIS_URL=redis://video-analysis-redis.abc123.cache.amazonaws.com:6379/0
REDIS_SSL=false
```

## 3. Security Groups Configuration

### Database Security Group:
- **Inbound Rules:**
  - PostgreSQL (5432) from EC2 security group
  - Redis (6379) from EC2 security group

### EC2 Security Group:
- **Inbound Rules:**
  - HTTP (80) from 0.0.0.0/0
  - HTTPS (443) from 0.0.0.0/0
  - SSH (22) from your IP

## 4. Alternative Database Options

### AWS RDS MySQL:
If you prefer MySQL over PostgreSQL:

1. Change Django settings:
```python
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.mysql',
        'NAME': os.getenv('DB_NAME', 'video_analysis'),
        'USER': os.getenv('DB_USER', 'admin'),
        'PASSWORD': os.getenv('DB_PASSWORD'),
        'HOST': os.getenv('DB_HOST'),
        'PORT': os.getenv('DB_PORT', '3306'),
        'OPTIONS': {
            'ssl': {'ssl-ca': None} if os.getenv('DB_SSL_MODE') == 'require' else {}
        }
    }
}
```

2. Update requirements.txt:
```
# Replace psycopg2-binary with:
mysqlclient>=2.1.0
```

### Amazon Aurora Serverless:
For variable workloads, consider Aurora Serverless:
- Automatically scales up/down
- Pay only for what you use
- Compatible with PostgreSQL/MySQL

## 5. Cost Optimization

### Free Tier Eligible Services:
- **RDS:** db.t2.micro or db.t3.micro (750 hours/month)
- **ElastiCache:** cache.t2.micro or cache.t3.micro (750 hours/month)
- **EC2:** t2.micro or t3.micro (750 hours/month)

### Production Recommendations:
- **RDS:** db.t3.small or larger with Multi-AZ
- **ElastiCache:** cache.t3.small with cluster mode
- **EC2:** t3.medium or larger

## 6. Database Migration

After setting up RDS, initialize your database:

```bash
# Connect to your EC2 instance
ssh -i your-key.pem ubuntu@your-ec2-ip

# Activate virtual environment
source /opt/video-analysis/venv/bin/activate

# Run migrations
cd /opt/video-analysis/backend/video_analysis
python manage.py migrate

# Create extensions (if using PostgreSQL)
python manage.py dbshell
CREATE EXTENSION IF NOT EXISTS vector;
\q

# Create superuser
python manage.py createsuperuser
```

## 7. Monitoring and Backup

### CloudWatch Monitoring:
- Enable Enhanced Monitoring for RDS
- Set up alerts for CPU, memory, and connections

### Automated Backups:
- RDS automatically backs up your database
- Set retention period (7-35 days)
- Consider point-in-time recovery

### ElastiCache Backup:
- Enable automatic backups for Redis
- Set backup retention period
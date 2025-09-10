# Deployment Troubleshooting Guide

## Greenlet Compilation Error Fix

If you're getting the greenlet compilation error with Python 3.13, use these solutions:

### Solution 1: Use Ultra-Minimal Requirements (Recommended)

1. **Use `render-ultra-minimal.yaml`** instead of `render.yaml`
2. **This removes `python-docx`** which might be pulling in greenlet
3. **Uses only essential packages** with guaranteed pre-compiled wheels

### Solution 2: Manual Render Configuration

If using the Render dashboard instead of YAML:

1. **Set Python Version**: `3.11.9` (not 3.13)
2. **Build Command**:
   ```bash
   pip install --only-binary=all --prefer-binary --no-build-isolation -r requirements-ultra-minimal.txt
   playwright install chromium
   ```
3. **Start Command**:
   ```bash
   gunicorn wsgi:application --bind 0.0.0.0:$PORT
   ```

### Solution 3: Alternative Requirements

If you need document processing, try this minimal set:

```txt
Flask==3.0.0
Flask-CORS==4.0.0
Werkzeug==3.0.1
gunicorn==21.2.0
requests==2.31.0
beautifulsoup4==4.12.2
python-dotenv==1.0.0
google-generativeai==0.3.2
reportlab==4.0.7
playwright==1.40.0
```

## Environment Variables Required

Set these in your Render dashboard:

- `GEMINI_API_KEY`: Your Google Gemini API key
- `SECRET_KEY`: Random secret key (Render can generate this)
- `ADMIN_PASSWORD`: Password for web interface
- `RENDER_API_KEY`: `8661c9b8981f234c27dd1a5a9a87af63`

## Common Issues

### 1. Greenlet Compilation Error
- **Cause**: Python 3.13 compatibility issues
- **Fix**: Use Python 3.11.9 and ultra-minimal requirements

### 2. Playwright Installation Issues
- **Cause**: Browser dependencies
- **Fix**: Ensure `playwright install chromium` runs after pip install

### 3. CORS Issues
- **Cause**: Frontend-backend communication
- **Fix**: Ensure Flask-CORS is installed and configured

### 4. Missing Environment Variables
- **Cause**: Required API keys not set
- **Fix**: Set all required environment variables in Render dashboard

## Testing Deployment

1. **Check Render logs** for any startup errors
2. **Test API endpoints** directly:
   ```bash
   curl https://your-app.onrender.com/
   ```
3. **Verify environment variables** are loaded correctly
4. **Test with frontend** to ensure CORS works

## Fallback Options

If all else fails:

1. **Use Docker deployment** instead of direct Python
2. **Deploy to Railway** or **Heroku** as alternatives
3. **Use serverless functions** for individual endpoints

## File Structure for Deployment

```
backend/
├── app.py                 # Main Flask app
├── wsgi.py               # WSGI entry point
├── requirements-ultra-minimal.txt  # Minimal dependencies
├── render-ultra-minimal.yaml      # Ultra-minimal deployment config
└── DEPLOYMENT_TROUBLESHOOTING.md  # This guide
```

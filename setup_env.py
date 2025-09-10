#!/usr/bin/env python3
"""
Setup script to create .env file from environment_config.txt
"""

import os
import shutil
from pathlib import Path

def main():
    """Create .env file from environment_config.txt template."""
    
    # Check if .env already exists
    env_file = Path('.env')
    config_template = Path('environment_config.txt')
    
    if env_file.exists():
        response = input(".env file already exists. Overwrite? (y/N): ")
        if response.lower() not in ['y', 'yes']:
            print("Setup cancelled.")
            return
    
    if not config_template.exists():
        print("Error: environment_config.txt not found!")
        return
    
    try:
        # Copy template to .env
        shutil.copy2(config_template, env_file)
        print("✅ .env file created successfully!")
        print("\n📝 Next steps:")
        print("1. Edit the .env file and update the following values:")
        print("   - GEMINI_API_KEY: Your Google Gemini API key")
        print("   - SECRET_KEY: A secure random string for Flask sessions")
        print("   - ADMIN_PASSWORD: A strong password for web access")
        print("2. Optionally add API keys for:")
        print("   - DEEPL_API_KEY: For high-quality translation")
        print("   - OPENAI_API_KEY: For GPT-based translation")
        print("\n🔒 Security reminder:")
        print("- Never commit .env to version control")
        print("- Use strong, unique passwords")
        print("- Rotate API keys regularly")
        
    except Exception as e:
        print(f"Error creating .env file: {e}")

if __name__ == '__main__':
    main()

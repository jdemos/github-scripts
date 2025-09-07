# Flask Web App for CodeQL Configuration Update
# Converts repositories to use extended query suite based on security configuration ID

import os
import requests
from flask import Flask, render_template, request, jsonify, flash, redirect, url_for
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = os.environ.get('FLASK_SECRET_KEY', 'your-secret-key-here')

# GitHub API configuration
GITHUB_API_BASE_URL = "https://api.github.com"
GITHUB_TOKEN = os.environ.get("CODE_SCANNING_PAT")
GITHUB_ORG = os.environ.get("GITHUB_ORG", "octodemo")

# Validate required environment variables
if not GITHUB_TOKEN:
    logger.error("CODE_SCANNING_PAT environment variable is required")
    raise ValueError("GitHub token is required. Set CODE_SCANNING_PAT environment variable.")

HEADERS = {
    "Authorization": f"token {GITHUB_TOKEN}",
    "Accept": "application/vnd.github.v3+json"
}


def get_associated_repos(org, config_id):
    """Get repositories associated with a code security configuration"""
    try:
        url = f"{GITHUB_API_BASE_URL}/orgs/{org}/code-security/configurations/{config_id}/repositories"
        params = {"status": "attached,enforced"}
        response = requests.get(url, headers=HEADERS, params=params)
        
        if response.status_code != 200:
            error_msg = f"Error retrieving repositories: {response.status_code} - {response.text}"
            logger.error(error_msg)
            return None, error_msg
        
        repos = response.json()
        logger.info(f"Found {len(repos)} repositories associated with configuration {config_id}")
        return repos, None
        
    except requests.exceptions.RequestException as e:
        error_msg = f"Network error: {str(e)}"
        logger.error(error_msg)
        return None, error_msg


def update_repo(org, repo_name):
    """Update a single repository to use the extended query suite"""
    try:
        url = f"{GITHUB_API_BASE_URL}/repos/{org}/{repo_name}/code-scanning/default-setup"
        payload = {"query_suite": "extended"}
        
        response = requests.patch(url, headers=HEADERS, json=payload)
        
        if response.status_code in [202, 200]:
            success_msg = f"Successfully updated {repo_name} to use extended query suite"
            logger.info(success_msg)
            return True, success_msg
        else:
            error_msg = f"Failed to update {repo_name}: {response.status_code} - {response.text}"
            logger.error(error_msg)
            return False, error_msg
            
    except requests.exceptions.RequestException as e:
        error_msg = f"Network error updating {repo_name}: {str(e)}"
        logger.error(error_msg)
        return False, error_msg


@app.route('/')
def index():
    """Main page with form to input security configuration ID"""
    return render_template('index.html', github_org=GITHUB_ORG)


@app.route('/update', methods=['POST'])
def update_config():
    """Process the configuration update request"""
    config_id = request.form.get('config_id', '').strip()
    
    if not config_id:
        flash('Please provide a security configuration ID', 'error')
        return redirect(url_for('index'))
    
    # Get associated repositories
    repos, error = get_associated_repos(GITHUB_ORG, config_id)
    
    if error:
        flash(f'Error retrieving repositories: {error}', 'error')
        return redirect(url_for('index'))
    
    if not repos:
        flash('No repositories found for this configuration ID', 'warning')
        return redirect(url_for('index'))
    
    # Process each repository
    results = []
    success_count = 0
    
    for repo in repos:
        repo_name = repo["repository"]["name"]
        success, message = update_repo(GITHUB_ORG, repo_name)
        
        results.append({
            'repo_name': repo_name,
            'success': success,
            'message': message
        })
        
        if success:
            success_count += 1
    
    return render_template('results.html', 
                         config_id=config_id,
                         results=results, 
                         total_repos=len(repos),
                         success_count=success_count,
                         github_org=GITHUB_ORG)


@app.route('/api/update', methods=['POST'])
def api_update_config():
    """API endpoint for programmatic access"""
    data = request.get_json()
    
    if not data or 'config_id' not in data:
        return jsonify({'error': 'config_id is required'}), 400
    
    config_id = data['config_id']
    
    # Get associated repositories
    repos, error = get_associated_repos(GITHUB_ORG, config_id)
    
    if error:
        return jsonify({'error': error}), 400
    
    if not repos:
        return jsonify({'message': 'No repositories found for this configuration ID'}), 200
    
    # Process each repository
    results = []
    success_count = 0
    
    for repo in repos:
        repo_name = repo["repository"]["name"]
        success, message = update_repo(GITHUB_ORG, repo_name)
        
        results.append({
            'repo_name': repo_name,
            'success': success,
            'message': message
        })
        
        if success:
            success_count += 1
    
    return jsonify({
        'config_id': config_id,
        'total_repos': len(repos),
        'success_count': success_count,
        'results': results
    })


@app.route('/health')
def health_check():
    """Health check endpoint"""
    return jsonify({'status': 'healthy', 'github_org': GITHUB_ORG})


if __name__ == '__main__':
    # Development server
    app.run(debug=True, host='0.0.0.0', port=4000)

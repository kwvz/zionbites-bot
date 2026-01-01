#!/usr/bin/env python3
"""
Health check endpoint for Railway deployment.
This helps Railway monitor if your bot is running.
"""

from flask import Flask, jsonify
import threading
import os
import logging

# Setup basic logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

@app.route('/')
def home():
    """Root endpoint - simple welcome message."""
    return """
    <html>
        <head>
            <title>ZionBites Bot Status</title>
            <style>
                body {
                    font-family: Arial, sans-serif;
                    text-align: center;
                    padding: 50px;
                    background-color: #f5f5f5;
                }
                .container {
                    background-color: white;
                    padding: 30px;
                    border-radius: 10px;
                    box-shadow: 0 2px 10px rgba(0,0,0,0.1);
                    max-width: 600px;
                    margin: 0 auto;
                }
                h1 {
                    color: #2c3e50;
                }
                .status {
                    color: #27ae60;
                    font-weight: bold;
                    font-size: 24px;
                }
                .info {
                    color: #7f8c8d;
                    margin-top: 20px;
                }
            </style>
        </head>
        <body>
            <div class="container">
                <h1>🦁 ZionBites Food Delivery Bot</h1>
                <p class="status">✅ Bot is running and healthy!</p>
                <p class="info">LMU's Smart Food Delivery - From Menu to Hall in Minutes!</p>
                <p class="info">
                    <a href="/health">Health Check JSON</a> | 
                    <a href="/ping">Ping Test</a>
                </p>
            </div>
        </body>
    </html>
    """

@app.route('/health')
def health():
    """Health check endpoint for Railway monitoring."""
    health_status = {
        "status": "healthy",
        "service": "zionbites-bot",
        "version": "1.0.0",
        "environment": os.environ.get("RAILWAY_ENVIRONMENT", "production"),
        "timestamp": get_current_time()
    }
    
    # Add some basic checks
    try:
        import sqlite3
        health_status["database"] = "sqlite3_available"
    except ImportError:
        health_status["database"] = "sqlite3_not_available"
    
    try:
        import requests
        health_status["requests"] = "available"
    except ImportError:
        health_status["requests"] = "not_available"
    
    return jsonify(health_status)

@app.route('/ping')
def ping():
    """Simple ping endpoint."""
    return jsonify({
        "message": "pong",
        "timestamp": get_current_time(),
        "service": "zionbites-bot"
    })

@app.route('/status')
def status():
    """Detailed status endpoint."""
    return jsonify({
        "service": "zionbites-bot",
        "status": "operational",
        "uptime": get_uptime(),
        "environment": os.environ.get("RAILWAY_ENVIRONMENT", "unknown"),
        "railway_public_domain": os.environ.get("RAILWAY_PUBLIC_DOMAIN", "not_set"),
        "port": os.environ.get("PORT", "8080"),
        "timestamp": get_current_time()
    })

def get_current_time():
    """Get current time in ISO format."""
    from datetime import datetime
    return datetime.now().isoformat()

def get_uptime():
    """Calculate uptime (simplified)."""
    import time
    try:
        # This would need a proper start time tracking in production
        return "always_up"
    except:
        return "unknown"

def start_health_check_server(port=8080):
    """Start the Flask health check server in a separate thread."""
    def run_server():
        try:
            logger.info(f"Starting health check server on port {port}")
            app.run(host='0.0.0.0', port=port, debug=False, threaded=True)
        except Exception as e:
            logger.error(f"Health check server error: {e}")
    
    # Start server in a daemon thread
    server_thread = threading.Thread(target=run_server, daemon=True)
    server_thread.start()
    return server_thread

if __name__ == '__main__':
    # Run directly if needed
    port = int(os.environ.get('PORT', 8080))
    logger.info(f"Starting ZionBites Health Check Server on port {port}")
    app.run(host='0.0.0.0', port=port, debug=False)
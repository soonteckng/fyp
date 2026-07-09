"""
Authlib OAuth singleton — import this everywhere instead of creating a new OAuth() instance.
Initialised by app.py via oauth.init_app(app) + oauth.register('google', ...).
"""

from authlib.integrations.flask_client import OAuth

oauth = OAuth()

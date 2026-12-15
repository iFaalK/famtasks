from app.api.v1 import auth, families, invites, users

routers = [auth.router, users.router, families.router, invites.router]

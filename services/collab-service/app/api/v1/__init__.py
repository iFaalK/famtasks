from app.api.v1 import activity, comments, ws

routers = [comments.router, activity.router, ws.router]

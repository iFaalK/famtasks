from app.api.v1 import calendar, events, ical

routers = [calendar.router, events.router, ical.router]

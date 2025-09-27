# storage.py
sessions = {}

def get_sessions():
    return sessions

def set_session(key, value):
    sessions[key] = value

def get_session(key):
    return sessions.get(key)
"""In-memory conversation state. All methods called under Users.lock."""
from uuid import uuid4

class Coordination:
    def __init__(self):
        self.endpoints = {}
        self.pending = {}  # recipient -> requester
        self.sessions = {}  # user -> (session ID, peer)

    def busy(self, user):
        return user in self.sessions or user in self.pending or user in self.pending.values()

    def handle(self, user, message, active):
        kind = message.get('type')
        payload = message.get('payload', {})
        def event(target, kind, **data):
            return target, {'type': kind, 'payload': data}
        def error(text):
            return [event(user, 'error', message=text)]
        if not isinstance(payload, dict): return error('Invalid payload')
        peer = payload.get('user')
        if kind == 'register_peer':
            port = payload.get('port')
            if type(port) is not int or not 1 <= port <= 65535 or self.busy(user): return error('Invalid port or busy user')
            self.endpoints[user] = port
            return [event(user, 'peer_registered', port=port)]
        if kind == 'users':
            return [event(user, 'users', users=[{'user': u, 'status': 'busy' if self.busy(u) else 'available'} for u in sorted(active) if u != user])]
        if kind == 'chat':
            if not isinstance(peer, str) or peer == user or peer not in active: return error('Invalid or offline user')
            if self.busy(user) or self.busy(peer): return error('User unavailable')
            self.pending[peer] = user
            return [event(user, 'request_sent', user=peer), event(peer, 'chat_request', user=user)]
        if kind in ('accept', 'reject'):
            if not isinstance(peer, str) or self.pending.get(user) != peer: return error('No matching invitation')
            if kind == 'accept' and (user not in self.endpoints or peer not in self.endpoints): return error('Both peers must register listening ports')
            del self.pending[user]
            if kind == 'reject': return [event(user, 'request_rejected', user=peer), event(peer, 'request_rejected', user=user)]
            sid = str(uuid4())
            self.sessions[user] = (sid, peer)
            self.sessions[peer] = (sid, user)
            return [event(user, 'session_started', user=peer, session_id=sid, role='responder', host='127.0.0.1', port=self.endpoints[peer]), event(peer, 'session_started', user=user, session_id=sid, role='initiator', host='127.0.0.1', port=self.endpoints[user])]
        if kind == 'end':
            if 'session_id' in payload and self.sessions.get(user, (None,))[0] != payload['session_id']: return error('Stale session')
            events = self.cleanup(user)
            return events + [event(user, 'ended', message='Conversation or invitation cleared')] if events else error('No active conversation or invitation')
        return error('Unsupported operation')

    def cleanup(self, user):
        events = []
        if user in self.sessions:
            sid, peer = self.sessions.pop(user)
            self.sessions.pop(peer, None)
            events.append((peer, {'type':'session_ended','payload':{'user':user,'session_id':sid}}))
        for recipient, requester in list(self.pending.items()):
            if user in (recipient, requester):
                del self.pending[recipient]
                peer = requester if recipient == user else recipient
                events.append((peer, {'type':'request_cancelled','payload':{'user':user}}))
        return events

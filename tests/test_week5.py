import unittest
import time
from client.peer import Peer

class PeerTests(unittest.TestCase):
    def test_direct_transport(self):
        messages=[]; failures=[]
        a=Peer('alice',failures.append,messages.append)
        b=Peer('bob',failures.append,messages.append)
        def wait(predicate):
            deadline=time.monotonic()+5
            while not predicate() and time.monotonic()<deadline: time.sleep(.02)
            self.assertTrue(predicate())
        try:
            b.start(dict(role='responder',user='alice',session_id='test',host='127.0.0.1',port=a.port))
            a.start(dict(role='initiator',user='bob',session_id='test',host='127.0.0.1',port=b.port))
            wait(lambda: a.conn is not None and b.conn is not None)
            a.send('hello bob'); b.send('hello alice')
            wait(lambda: "[Peer alice] 'hello bob'" in messages and "[Peer bob] 'hello alice'" in messages)
            a.end(); wait(lambda: failures==['test'])
            self.assertIsNone(b.conn)
        finally: a.close(); b.close()

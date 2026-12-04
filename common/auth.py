from common import crypto as c
from common.protocol import send_message, receive_message

def expect(sock, kind):
    msg=receive_message(sock)
    if msg is None or msg.get('type')!=kind: raise ValueError(f'Expected {kind}')
    return msg

def client_auth(sock,user,key):
    private=c.ephemeral(); cn=c.nonce(); x=c.share(private)
    send_message(sock,{'type':'auth_init','user':user,'nonce':cn,'share':x})
    challenge=expect(sock,'auth_challenge'); sn=challenge['nonce']; y=challenge['share']
    context=c.transcript(user,cn,sn,x,y)
    channel=c.Channel(c.shared(private,y),context,user)
    send_message(sock,{'type':'auth_proof','signature':c.sign(key,context)})
    result=channel.open(expect(sock,'protected'))
    if result.get('type')!='auth_success': raise ValueError(result.get('message','Authentication rejected'))
    return channel

def server_auth(sock,users):
    init=expect(sock,'auth_init'); user=init['user']
    if not isinstance(user,str) or user not in users.public_keys: raise ValueError('Unknown user')
    cn=init['nonce']; x=init['share']; private=c.ephemeral(); sn=c.nonce(); y=c.share(private)
    context=c.transcript(user,cn,sn,x,y); secret=c.shared(private,x)
    send_message(sock,{'type':'auth_challenge','nonce':sn,'share':y})
    proof=expect(sock,'auth_proof'); c.verify(users.public_keys[user],proof['signature'],context)
    return user,c.Channel(secret,context,user,server=True)

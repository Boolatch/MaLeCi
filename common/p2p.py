"""Direct Client-to-Client mutual authenticated Diffie-Hellman handshake."""
from common import crypto as c
from common.protocol import send_message, receive_message


def expect(sock, kind):
    msg = receive_message(sock)
    if msg is None or msg.get('type') != kind:
        raise ValueError(f'Expected {kind}')
    return msg


def peer_transcript(session_id, initiator, responder, n_init, n_resp, x, y):
    if len(c.unb64(n_init)) != 32 or len(c.unb64(n_resp)) != 32:
        raise ValueError('Invalid peer nonce')
    return c.canonical({
        'protocol': 'secure-im-p2p-v1',
        'session_id': session_id,
        'initiator': initiator,
        'responder': responder,
        'init_nonce': n_init,
        'resp_nonce': n_resp,
        'init_share': x,
        'resp_share': y,
    })


def p2p_initiator_handshake(sock, session_id, my_user, peer_user, my_priv_key, peer_pub_key):
    priv = c.ephemeral()
    n_i = c.nonce()
    x = c.share(priv)
    send_message(sock, {
        'type': 'p2p_init',
        'session_id': session_id,
        'user': my_user,
        'peer': peer_user,
        'nonce': n_i,
        'share': x,
    })

    resp = expect(sock, 'p2p_resp')
    if (resp.get('session_id') != session_id
            or resp.get('user') != peer_user
            or resp.get('peer') != my_user):
        raise ValueError('Peer identity or session mismatch')

    n_r = resp['nonce']
    y = resp['share']
    context = peer_transcript(session_id, my_user, peer_user, n_i, n_r, x, y)
    c.verify(peer_pub_key, resp['signature'], context)

    secret = c.shared(priv, y)
    pair_id = f'{my_user}<->{peer_user}'
    channel = c.Channel(
        secret, context, user=pair_id, server=False,
        domain='secure-im-p2p-v1', roles=('i2r', 'r2i'), sid=session_id,
    )

    send_message(sock, {'type': 'p2p_proof', 'signature': c.sign(my_priv_key, context)})
    ready = channel.open(expect(sock, 'protected'))
    if ready.get('type') != 'p2p_ready' or ready.get('session_id') != session_id:
        raise ValueError('Peer failed to confirm secure session')
    return channel


def p2p_responder_handshake(sock, session_id, my_user, peer_user, my_priv_key, peer_pub_key):
    init = expect(sock, 'p2p_init')
    if (init.get('session_id') != session_id
            or init.get('user') != peer_user
            or init.get('peer') != my_user):
        raise ValueError('Peer identity or session mismatch')

    n_i = init['nonce']
    x = init['share']
    priv = c.ephemeral()
    n_r = c.nonce()
    y = c.share(priv)
    context = peer_transcript(session_id, peer_user, my_user, n_i, n_r, x, y)
    secret = c.shared(priv, x)

    send_message(sock, {
        'type': 'p2p_resp',
        'session_id': session_id,
        'user': my_user,
        'peer': peer_user,
        'nonce': n_r,
        'share': y,
        'signature': c.sign(my_priv_key, context),
    })

    proof = expect(sock, 'p2p_proof')
    c.verify(peer_pub_key, proof['signature'], context)

    pair_id = f'{peer_user}<->{my_user}'
    channel = c.Channel(
        secret, context, user=pair_id, server=True,
        domain='secure-im-p2p-v1', roles=('i2r', 'r2i'), sid=session_id,
    )
    send_message(sock, channel.seal({'type': 'p2p_ready', 'session_id': session_id}))
    return channel
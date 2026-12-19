"""RSA-OAEP (SHA-256, MGF1-SHA-256, empty label) in pure Python, for the offline app (19 Dec 2026).

Pyodide's `cryptography` build has no RSA-OAEP ("UnsupportedAlgorithm"), though it generates keys and does AES-GCM.
The page seals the join and rekey docs with WebCrypto RSA-OAEP SHA-256, and ref.py / verify.py open them with
key.decrypt(...). offline.install() wraps the loaded private key so that decrypt falls back to this when the library
refuses; elsewhere the library itself is used. Checked against `cryptography` natively (offline_check below).
"""
import hashlib, os

H = hashlib.sha256
HLEN = 32


def _mgf1(seed, n):
    out, c = b'', 0
    while len(out) < n:
        out += H(seed + c.to_bytes(4, 'big')).digest()
        c += 1
    return out[:n]


def _xor(a, b):
    return bytes(x ^ y for x, y in zip(a, b))


def decrypt(priv_numbers, ct):
    pn = priv_numbers
    n = pn.public_numbers.n
    k = (n.bit_length() + 7) // 8
    if len(ct) != k:
        raise ValueError('Decryption failed')
    c = int.from_bytes(ct, 'big')
    m1 = pow(c, pn.dmp1, pn.p)           # CRT
    m2 = pow(c, pn.dmq1, pn.q)
    m = m2 + pn.q * ((pn.iqmp * (m1 - m2)) % pn.p)
    em = m.to_bytes(k, 'big')
    y, ms, mdb = em[0], em[1:1 + HLEN], em[1 + HLEN:]
    seed = _xor(ms, _mgf1(mdb, HLEN))
    db = _xor(mdb, _mgf1(seed, k - HLEN - 1))
    if y != 0 or db[:HLEN] != H(b'').digest():
        raise ValueError('Decryption failed')
    i = HLEN
    while i < len(db) and db[i] == 0:
        i += 1
    if i >= len(db) or db[i] != 1:
        raise ValueError('Decryption failed')
    return db[i + 1:]


def encrypt(pub_numbers, msg):
    """For tests only (the app encrypts in the page with WebCrypto)."""
    n, e = pub_numbers.n, pub_numbers.e
    k = (n.bit_length() + 7) // 8
    ps = b'\x00' * (k - len(msg) - 2 * HLEN - 2)
    db = H(b'').digest() + ps + b'\x01' + msg
    seed = os.urandom(HLEN)
    mdb = _xor(db, _mgf1(seed, k - HLEN - 1))
    ms = _xor(seed, _mgf1(mdb, HLEN))
    return pow(int.from_bytes(b'\x00' + ms + mdb, 'big'), e, n).to_bytes(k, 'big')


class _Key:
    """A private key whose decrypt falls back to the pure-Python OAEP."""
    def __init__(self, real):
        self._real = real

    def __getattr__(self, a):
        return getattr(self._real, a)

    def decrypt(self, ct, pad):
        try:
            return self._real.decrypt(ct, pad)
        except Exception as e:
            if type(e).__name__ != 'UnsupportedAlgorithm':
                raise
            return decrypt(self._real.private_numbers(), ct)


def install():
    from cryptography.hazmat.primitives import serialization
    if getattr(serialization.load_pem_private_key, '_oaep', False):
        return
    orig = serialization.load_pem_private_key

    def load(*a, **kw):
        return _Key(orig(*a, **kw))
    load._oaep = True
    serialization.load_pem_private_key = load


if __name__ == '__main__':      # offline_check: agrees with the library both ways
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding, rsa
    k = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    P = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)
    for msg in (b'', b'x', os.urandom(200)):
        assert decrypt(k.private_numbers(), k.public_key().encrypt(msg, P)) == msg
        assert k.decrypt(encrypt(k.public_key().public_numbers(), msg), P) == msg
    print('oaep ok')

#!/usr/bin/env python3
"""Ed25519 signing for the Tork Store index (mandatory).

Modelled on the Spore registry's signature system, with one
deliberate difference: in the Tork Store signing is not opt-in.
Every publisher registers an identity record
(index/publishers/<id>.toml) carrying an Ed25519 public key and a
self-signed identity proof, and every package version carries a
signature by that registered key. The validator verifies both
cryptographically; an unsigned or badly signed entry cannot merge.

All cryptography is OpenSSL's (via the `cryptography` package when
installed, else the openssl CLI present on GitHub runners and most
developer machines). Nothing is hand-rolled. When no Ed25519
implementation is available, verification returns None so callers
fail loud instead of silently accepting an unverified entry.
"""
import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

# SubjectPublicKeyInfo DER prefix for Ed25519 (RFC 8410):
# SEQUENCE { SEQUENCE { OID 1.3.101.112 }, BIT STRING key }.
SPKI_PREFIX = bytes.fromhex("302a300506032b6570032100")


def entry_payload(name, version, publisher, repository, ref,
                  distribution, artifact_url, sha256):
    """Canonical signed bytes for one package version (payload v1)."""
    return ("tork-entry-v1\n"
            f"name={name}\nversion={version}\npublisher={publisher}\n"
            f"repository={repository}\nref={ref}\n"
            f"distribution={distribution}\n"
            f"artifact_url={artifact_url or ''}\n"
            f"sha256={sha256 or ''}\n").encode("utf-8")


def publisher_payload(publisher_id, name, identity_url, public_key):
    """Canonical signed bytes for a publisher identity record (v1).

    Signing this with the registered key proves the publisher holds
    the private half of the key they claim, bound to their id, name
    and identity URL."""
    return ("tork-publisher-v1\n"
            f"id={publisher_id}\nname={name}\n"
            f"identity_url={identity_url}\n"
            f"public_key={public_key}\n").encode("utf-8")


def ed25519_hex(value, n):
    """'ed25519:<n lowercase hex>' -> hex string, or '' if malformed."""
    if not isinstance(value, str) or not value.startswith("ed25519:"):
        return ""
    hexpart = value[len("ed25519:"):]
    if len(hexpart) != n:
        return ""
    if any(c not in "0123456789abcdef" for c in hexpart):
        return ""
    return hexpart


def fingerprint(public_key):
    """Short human-checkable fingerprint of a public key."""
    hexpart = ed25519_hex(public_key, 64)
    if not hexpart:
        return ""
    digest = hashlib.sha256(bytes.fromhex(hexpart)).hexdigest()
    return ":".join(digest[i:i + 4] for i in range(0, 32, 4))


def _openssl(args, **kw):
    openssl = shutil.which("openssl")
    if not openssl:
        return None
    return subprocess.run([openssl] + args, capture_output=True, **kw)


def verify(payload, signature, public_key):
    """True/False for a well-formed signature/key pair, or None when
    no Ed25519 implementation is available on this machine."""
    sig_hex = ed25519_hex(signature, 128)
    key_hex = ed25519_hex(public_key, 64)
    if not sig_hex or not key_hex:
        return False
    sig, key = bytes.fromhex(sig_hex), bytes.fromhex(key_hex)
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PublicKey)
        from cryptography.exceptions import InvalidSignature
    except ImportError:
        pass
    else:
        try:
            Ed25519PublicKey.from_public_bytes(key).verify(sig, payload)
            return True
        except InvalidSignature:
            return False
    tmp = tempfile.mkdtemp(prefix="tork-verify-")
    try:
        key_path = os.path.join(tmp, "key.der")
        sig_path = os.path.join(tmp, "sig.bin")
        msg_path = os.path.join(tmp, "msg.bin")
        Path(key_path).write_bytes(SPKI_PREFIX + key)
        Path(sig_path).write_bytes(sig)
        Path(msg_path).write_bytes(payload)
        proc = _openssl(["pkeyutl", "-verify", "-pubin",
                         "-inkey", key_path, "-keyform", "DER",
                         "-rawin", "-in", msg_path,
                         "-sigfile", sig_path])
        if proc is None:
            return None
        return proc.returncode == 0
    except OSError:
        return None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def public_key_of(private_key_path):
    """'ed25519:<hex>' public half of a PEM private key file."""
    try:
        from cryptography.hazmat.primitives import serialization
    except ImportError:
        pass
    else:
        key = serialization.load_pem_private_key(
            Path(private_key_path).read_bytes(), password=None)
        raw = key.public_key().public_bytes(
            serialization.Encoding.Raw,
            serialization.PublicFormat.Raw)
        return "ed25519:" + raw.hex()
    proc = _openssl(["pkey", "-in", str(private_key_path),
                     "-pubout", "-outform", "DER"])
    if proc is None or proc.returncode != 0:
        raise SystemExit(
            f"cannot read signing key {private_key_path} "
            "(openssl CLI not available or key malformed)")
    der = proc.stdout
    if not der.startswith(SPKI_PREFIX) or len(der) != len(SPKI_PREFIX) + 32:
        raise SystemExit(f"{private_key_path} is not an Ed25519 key")
    return "ed25519:" + der[len(SPKI_PREFIX):].hex()


def sign(payload, private_key_path):
    """Sign payload bytes; returns 'ed25519:<128 hex>'."""
    try:
        from cryptography.hazmat.primitives import serialization
    except ImportError:
        pass
    else:
        key = serialization.load_pem_private_key(
            Path(private_key_path).read_bytes(), password=None)
        return "ed25519:" + key.sign(payload).hex()
    tmp = tempfile.mkdtemp(prefix="tork-sign-")
    try:
        msg_path = os.path.join(tmp, "msg.bin")
        sig_path = os.path.join(tmp, "sig.bin")
        Path(msg_path).write_bytes(payload)
        proc = _openssl(["pkeyutl", "-sign", "-inkey",
                         str(private_key_path), "-rawin",
                         "-in", msg_path, "-out", sig_path])
        if proc is None:
            raise SystemExit("openssl CLI not available; cannot sign")
        if proc.returncode != 0:
            raise SystemExit(
                f"signing failed with key {private_key_path}: "
                + proc.stderr.decode("utf-8", "replace").strip())
        return "ed25519:" + Path(sig_path).read_bytes().hex()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def keygen(private_key_path, force=False):
    """Create an Ed25519 keypair. Private key PEM (mode 0600) at
    private_key_path, public half in '<path>.pub'. Returns the
    'ed25519:<hex>' public key. Refuses to overwrite without force."""
    path = Path(private_key_path).expanduser()
    if path.exists() and not force:
        raise SystemExit(f"{path} exists; pass --force to replace it "
                         "(old signatures stay valid, but nobody can "
                         "sign as the old key again)")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PrivateKey)
    except ImportError:
        proc = _openssl(["genpkey", "-algorithm", "ED25519",
                         "-out", str(path)])
        if proc is None:
            raise SystemExit("openssl CLI not available; cannot keygen")
        if proc.returncode != 0:
            raise SystemExit("keygen failed: "
                             + proc.stderr.decode("utf-8",
                                                  "replace").strip())
    else:
        key = Ed25519PrivateKey.generate()
        path.write_bytes(key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption()))
    os.chmod(path, 0o600)
    public = public_key_of(path)
    Path(str(path) + ".pub").write_text(public + "\n", encoding="utf-8")
    return public


# --- Post-quantum hybrid leg (ML-DSA-65, FIPS 204) ---
# Additive: a publisher may register `mldsa_public_key` and a
# version may carry `mldsa_signature` over the same canonical
# payload. When present both MUST verify; when no ML-DSA
# implementation is available verification returns None so the
# validator fails loud. Classical-only entries stay valid during
# the transition; mandatory Ed25519 is unchanged.
MLDSA65_PK_BYTES = 1952
MLDSA65_SIG_BYTES = 3309


def mldsa_hex(value, nbytes, prefix):
    """True if value is '<prefix>' + lowercase hex of nbytes."""
    if not isinstance(value, str) or not value.startswith(prefix):
        return False
    hexpart = value[len(prefix):]
    if len(hexpart) != nbytes * 2:
        return False
    try:
        bytes.fromhex(hexpart)
    except ValueError:
        return False
    return hexpart == hexpart.lower()


def verify_mldsa(payload, signature, public_key):
    """Verify ML-DSA-65; True/False, or None if unavailable."""
    try:
        from cryptography.hazmat.primitives.asymmetric import mldsa
    except Exception:
        return None
    try:
        pk = bytes.fromhex(public_key.split(":", 1)[1])
        sig = bytes.fromhex(signature.split(":", 1)[1])
        key = mldsa.MLDSA65PublicKey.from_public_bytes(pk)
        key.verify(sig, payload)
        return True
    except Exception:
        return False

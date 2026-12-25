"""Persistent self-signed TLS certificate with a stable SPKI pin."""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

_VALIDITY_DAYS = 3650  # 10 years


def load_or_create_cert(config_dir: Path, hostname: str, lan_ip: str) -> tuple[Path, Path, str]:
    """Return ``(cert_path, key_path, spki_pin)``, reusing existing files.

    Creates an EC P-256 self-signed certificate with SANs for localhost,
    ``127.0.0.1``, the hostname and ``lan_ip``, valid for 10 years. The
    private key file is written with mode 0600. On subsequent calls the
    existing files are reused so the pin stays stable across restarts.
    """
    config_dir = Path(config_dir)
    config_dir.mkdir(parents=True, exist_ok=True)
    cert_path = config_dir / "server.pem"
    key_path = config_dir / "server.key"

    if cert_path.exists() and key_path.exists():
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
    else:
        cert = _create_cert(hostname, lan_ip, cert_path, key_path)

    spki_der = cert.public_key().public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    spki_pin = "sha256/" + base64.b64encode(hashlib.sha256(spki_der).digest()).decode()
    return cert_path, key_path, spki_pin


def _create_cert(hostname: str, lan_ip: str, cert_path: Path, key_path: Path):
    private_key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hostname)])
    now = datetime.now(timezone.utc)
    san = x509.SubjectAlternativeName([
        x509.DNSName("localhost"),
        x509.DNSName(hostname),
        x509.IPAddress(ipaddress.IPv4Address("127.0.0.1")),
        x509.IPAddress(ipaddress.ip_address(lan_ip)),
    ])
    cert = (
        x509.CertificateBuilder()
        .issuer_name(name)
        .subject_name(name)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now + timedelta(days=_VALIDITY_DAYS))
        .add_extension(san, critical=False)
        .sign(private_key, hashes.SHA256())
    )
    key_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    )
    fd = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(key_pem)
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return cert

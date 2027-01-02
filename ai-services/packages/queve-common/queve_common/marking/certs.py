"""The certificates of the signature of C2PA (docs/design/content-marking.md, 4): what C2PA asks of the certificate
that signs a manifest (its specification 2.2, 14.5), checked, and a chain of tests (root, intermediate and leaf) for
the unit tests. With `cryptography` (the extra "marking").

The chains of a deployment are made by scripts/content-signing.sh, with openssl: one of tests in cpu and sim, made by
itself; in production, a leaf of the intermediate of queve, whose root is made in a ceremony by people (CA4).
"""

from __future__ import annotations

import datetime
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID, ObjectIdentifier

# The extended key usages of the leaf: that of C2PA, and that of the signature of documents (RFC 9336), which the
# validators of before c2pa-kp-claimSigning take.
CLAIM_SIGNING = ObjectIdentifier("1.3.6.1.4.1.62558.2.1")
DOCUMENT_SIGNING = ObjectIdentifier("1.3.6.1.5.5.7.3.36")
# The longest validity of a leaf that C2PA admits at its level 1; ours last 90 days (CA1).
MAX_LEAF_DAYS = 366


def leaf_problems(cert: x509.Certificate) -> list[str]:
    """What the leaf certificate lacks to sign manifests of C2PA with ES256, as C2PA and CA1 ask; empty if nothing."""
    problems = []
    key = cert.public_key()
    if not isinstance(key, ec.EllipticCurvePublicKey) or key.curve.name != "secp256r1":
        problems.append("the key is not ECDSA P-256 (ES256)")
    try:
        basic = cert.extensions.get_extension_for_class(x509.BasicConstraints)
        if basic.value.ca:
            problems.append("it is a CA: a CA never signs manifests")
    except x509.ExtensionNotFound:
        pass
    try:
        usage = cert.extensions.get_extension_for_class(x509.KeyUsage)
        if not usage.critical:
            problems.append("keyUsage is not critical")
        if not usage.value.digital_signature:
            problems.append("keyUsage has no digitalSignature")
        if usage.value.key_cert_sign or usage.value.crl_sign:
            problems.append("keyUsage lets it sign certificates or CRLs")
    except x509.ExtensionNotFound:
        problems.append("no keyUsage")
    try:
        eku = cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
        if CLAIM_SIGNING not in eku:
            problems.append("its extended key usage has no c2pa-kp-claimSigning (1.3.6.1.4.1.62558.2.1)")
        if DOCUMENT_SIGNING not in eku:
            problems.append("its extended key usage has no id-kp-documentSigning (1.3.6.1.5.5.7.3.36)")
        if ExtendedKeyUsageOID.ANY_EXTENDED_KEY_USAGE in eku:
            problems.append("its extended key usage has anyExtendedKeyUsage")
    except x509.ExtensionNotFound:
        problems.append("no extended key usage")
    days = (cert.not_valid_after_utc - cert.not_valid_before_utc).days
    if days > MAX_LEAF_DAYS:
        problems.append(f"it is valid for {days} days, more than {MAX_LEAF_DAYS}")
    return problems


def load_chain(pem: bytes) -> list[x509.Certificate]:
    return x509.load_pem_x509_certificates(pem)


# -- A chain of tests (the unit tests; a deployment makes its own with scripts/content-signing.sh) --------------------

def _name(organization: str, common: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, organization),
                      x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, "queve"),
                      x509.NameAttribute(NameOID.COMMON_NAME, common)])


def _certificate(subject, key, issuer, issuer_key, *, days: int, ca: bool, path_length: int | None = None,
                 eku: list | None = None, now: datetime.datetime) -> x509.Certificate:
    builder = (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer).public_key(key.public_key())
               .serial_number(x509.random_serial_number())
               .not_valid_before(now - datetime.timedelta(minutes=5))
               .not_valid_after(now + datetime.timedelta(days=days))
               .add_extension(x509.BasicConstraints(ca=ca, path_length=path_length), critical=True)
               .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
               .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False, key_encipherment=False,
                                            data_encipherment=False, key_agreement=False, key_cert_sign=ca,
                                            crl_sign=ca, encipher_only=False, decipher_only=False), critical=True))
    if issuer_key is not key:
        builder = builder.add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer_key.public_key()),
                                        critical=False)
    if eku:
        # That of a time-stamping authority, critical and alone (RFC 3161, 2.3).
        alone = eku == [ExtendedKeyUsageOID.TIME_STAMPING]
        builder = builder.add_extension(x509.ExtendedKeyUsage(eku), critical=alone)
    algorithm = hashes.SHA384() if issuer_key.curve.name == "secp384r1" else hashes.SHA256()
    return builder.sign(issuer_key, algorithm)


def _pem(cert: x509.Certificate) -> bytes:
    return cert.public_bytes(serialization.Encoding.PEM)


def make_test_chain(folder: Path, *, organization: str = "queve (pruebas)", leaf_days: float = 90,
                    eku: list | None = None) -> Path:
    """A root, an intermediate and a leaf of tests in `folder`, as a deployment has them: chain.pem (the leaf and the
    intermediate), key.pem (the key of the leaf) and root.pem (the anchor of the validator)."""
    now = datetime.datetime.now(datetime.timezone.utc)
    folder.mkdir(parents=True, exist_ok=True)
    root_key = ec.generate_private_key(ec.SECP384R1())
    root_name = _name(organization, "queve Content Credentials Test Root CA")
    root = _certificate(root_name, root_key, root_name, root_key, days=3650, ca=True, path_length=1, now=now)
    inter_key = ec.generate_private_key(ec.SECP384R1())
    inter = _certificate(_name(organization, "queve Claim Signing Test CA"), inter_key, root.subject, root_key,
                         days=1825, ca=True, path_length=0, now=now)
    leaf_key = ec.generate_private_key(ec.SECP256R1())
    leaf = _certificate(_name(organization, "queve content signer (tests)"), leaf_key, inter.subject, inter_key,
                        days=leaf_days, ca=False, eku=eku if eku is not None else [CLAIM_SIGNING, DOCUMENT_SIGNING],
                        now=now)
    (folder / "root.pem").write_bytes(_pem(root))
    (folder / "chain.pem").write_bytes(_pem(leaf) + _pem(inter))
    key = folder / "key.pem"
    key.write_bytes(leaf_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
    key.chmod(0o600)
    return folder

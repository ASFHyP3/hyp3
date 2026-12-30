from urllib.error import HTTPError

import jwt
import pytest

from hyp3_api import auth
from test_api import conftest


def test_decode_asf_cookie():
    cookie = conftest.get_mock_jwt_cookie('user', lifetime_in_seconds=100, access_token='token')

    user, token = auth.decode_asf_cookie(cookie)
    assert user == 'user'
    assert token == 'token'


def test_decode_edl_bearer_token(jwks_client, edl_private_key):
    bearer_token = jwt.encode({'uid': 'test-user'}, edl_private_key, algorithm='RS256')

    user, token = auth.decode_edl_bearer_token(bearer_token, jwks_client)
    assert user == 'test-user'
    assert token == bearer_token


def test_get_jwks_client(jwks_client):
    assert 'urs.earthdata.nasa.gov' in jwks_client.uri


def test_bad_bearer_token(jwks_client):
    with pytest.raises(auth.InvalidTokenException, match=r'^Invalid authorization token provided'):
        auth.decode_edl_bearer_token('bad token', jwks_client)


def test_bad_asf_cookie():
    with pytest.raises(auth.InvalidTokenException, match=r'^Invalid authorization cookie provided'):
        auth.decode_asf_cookie('bad token')


@pytest.mark.network
def test_edl_signing_key_exists():
    try:
        signing_key = auth.get_jwks_client().get_signing_key('edljwtpubkey_ops')
    except jwt.exceptions.PyJWKClientConnectionError as e:
        # PyJWT also raises this error for HTTP errors, but a 4xx could mean that EDL has moved its keys
        if isinstance(e.__cause__, HTTPError) and e.__cause__.code < 500:
            raise
        pytest.skip(f'Could not reach EDL: {e}')

    assert signing_key.key_id == 'edljwtpubkey_ops'


@pytest.fixture
def jwks_client(mock_edl_jwks):
    return auth.get_jwks_client()

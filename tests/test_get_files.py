import io
import json
import os
import shutil
from pathlib import Path
from unittest.mock import patch

import pystac
import pytest
from botocore.exceptions import ClientError
from botocore.response import StreamingBody
from botocore.stub import Stubber

import get_files


@pytest.fixture(autouse=True)
def setup_env(monkeypatch):
    monkeypatch.setenv('BUCKET', 'myBucket')
    monkeypatch.setenv('AWS_REGION', 'myRegion')


@pytest.fixture
def s3_stubber():
    with Stubber(get_files.S3_CLIENT) as stubber:
        yield stubber
        stubber.assert_no_pending_responses()


def stub_bucket_head(s3_stubber: Stubber, bucket, region):
    params = {'Bucket': bucket}
    s3_response = {'BucketRegion': region}
    s3_stubber.add_response(method='head_bucket', expected_params=params, service_response=s3_response)


def test_get_download_url(monkeypatch, s3_stubber: Stubber):
    assert os.getenv('DISTRIBUTION_URL') is None
    stub_bucket_head(s3_stubber, 'myBucket', 'myRegion')
    assert get_files.get_download_url('myBucket', 'myKey') == 'https://myBucket.s3.myRegion.amazonaws.com/myKey'

    monkeypatch.setenv('DISTRIBUTION_URL', '')
    stub_bucket_head(s3_stubber, 'myBucket', 'myRegion')
    assert get_files.get_download_url('myBucket', 'myKey') == 'https://myBucket.s3.myRegion.amazonaws.com/myKey'

    monkeypatch.setenv('DISTRIBUTION_URL', 'https://foo.com/')
    assert get_files.get_download_url('myBucket', 'myKey') == 'https://foo.com/myKey'

    monkeypatch.setenv('DISTRIBUTION_URL', 'https://foo.com')
    assert get_files.get_download_url('myBucket', 'myKey') == 'https://foo.com/myKey'

    stub_bucket_head(s3_stubber, 'userBucket', 'userRegion')
    assert get_files.get_download_url('userBucket', 'myKey') == 'https://userBucket.s3.userRegion.amazonaws.com/myKey'

    monkeypatch.delenv('DISTRIBUTION_URL')
    stub_bucket_head(s3_stubber, 'userBucket', 'userRegion')
    assert get_files.get_download_url('userBucket', 'myKey') == 'https://userBucket.s3.userRegion.amazonaws.com/myKey'


def stub_expiration(s3_stubber: Stubber, bucket, key, expires=True):
    params = {'Bucket': bucket, 'Key': key}
    s3_response = {}
    if expires:
        s3_response['Expiration'] = (
            'expiry-date="Wed, 01 Jan 2020 00:00:00 UTC", rule-id="MDQxMzRmZTgtNDFlMi00Y2UwLWIyZjEtMTEzYTllNDNjYjJk"'
        )

    s3_stubber.add_response(method='get_object', expected_params=params, service_response=s3_response)


def test_get_expiration(s3_stubber: Stubber):
    stub_expiration(s3_stubber, 'myBucket', 'myKey', expires=True)
    response = get_files.get_expiration_time('myBucket', 'myKey')
    assert response == '2020-01-01T00:00:00+00:00'

    stub_expiration(s3_stubber, 'userBucket', 'userKey', expires=False)
    response = get_files.get_expiration_time('userBucket', 'userKey')
    assert response == '2120-10-21T00:00:00+00:00'


def stub_get_object_tagging(s3_stubber: Stubber, bucket, key, file_type):
    params = {'Bucket': bucket, 'Key': key}
    s3_response = {'TagSet': [{'Key': 'file_type', 'Value': file_type}]}
    s3_stubber.add_response(method='get_object_tagging', expected_params=params, service_response=s3_response)


def test_get_file_type(s3_stubber: Stubber):
    stub_get_object_tagging(s3_stubber, 'myBucket', 'myKey', file_type='product')
    response = get_files.get_object_file_type('myBucket', 'myKey')
    assert response == 'product'


def test_visible_product():
    assert not get_files.visible_product('myFile.tif')
    assert not get_files.visible_product('myFile.xml')
    assert not get_files.visible_product('myFile.md.txt')
    assert get_files.visible_product('myFile.zip')
    assert get_files.visible_product('myFile.nc')

    assert not get_files.visible_product(Path('myFile.tif'))
    assert not get_files.visible_product(Path('myFile.xml'))
    assert not get_files.visible_product(Path('myFile.md.txt'))
    assert get_files.visible_product(Path('myFile.zip'))
    assert get_files.visible_product(Path('myFile.nc'))


def stub_list_files(s3_stubber: Stubber, job_id, bucket, contents):
    params = {
        'Bucket': bucket,
        'Prefix': job_id,
    }
    s3_response = {
        'Contents': contents,
    }
    s3_stubber.add_response('list_objects_v2', expected_params=params, service_response=s3_response)


def test_get_files_zipped_product(s3_stubber: Stubber):
    files = [
        {
            'Key': 'myJobId/myProduct.zip',
            'Size': 50,
        },
        {
            'Key': 'myJobId/myProduct.tif',
            'Size': 30,
        },
        {
            'Key': 'myJobId/myThumbnail.png',
            'Size': 5,
        },
        {
            'Key': 'myJobId/myBrowse.png',
            'Size': 10,
        },
        {
            'Key': 'myJobId/myBrowse_rgb.png',
            'Size': 10,
        },
    ]
    stub_list_files(s3_stubber, 'myJobId', 'myBucket', files)
    stub_bucket_head(s3_stubber, 'myBucket', 'myRegion')
    stub_get_object_tagging(s3_stubber, 'myBucket', 'myJobId/myProduct.zip', 'product')
    stub_expiration(s3_stubber, 'myBucket', 'myJobId/myProduct.zip')
    stub_bucket_head(s3_stubber, 'myBucket', 'myRegion')
    stub_get_object_tagging(s3_stubber, 'myBucket', 'myJobId/myProduct.tif', 'product')
    stub_bucket_head(s3_stubber, 'myBucket', 'myRegion')
    stub_get_object_tagging(s3_stubber, 'myBucket', 'myJobId/myThumbnail.png', 'amp_thumbnail')
    stub_bucket_head(s3_stubber, 'myBucket', 'myRegion')
    stub_get_object_tagging(s3_stubber, 'myBucket', 'myJobId/myBrowse.png', 'amp_browse')
    stub_bucket_head(s3_stubber, 'myBucket', 'myRegion')
    stub_get_object_tagging(s3_stubber, 'myBucket', 'myJobId/myBrowse_rgb.png', 'rgb_browse')

    event = {'job_id': 'myJobId', 'bucket': 'myBucket', 'bucket_prefix': 'myJobId'}
    with patch('dynamo.jobs.get_job') as mock_get_job:
        with patch('dynamo.jobs.update_job') as mock_update_job:
            mock_get_job.return_value = {
                'job_id': 'myJobId',
                'bucket': 'myBucket',
                'bucket_prefix': 'myJobId',
            }
            get_files.lambda_handler(event, None)
            mock_update_job.assert_called_once_with(
                {
                    'job_id': 'myJobId',
                    'expiration_time': '2020-01-01T00:00:00+00:00',
                    'files': [
                        {
                            'url': 'https://myBucket.s3.myRegion.amazonaws.com/myJobId/myProduct.zip',
                            's3': {
                                'bucket': 'myBucket',
                                'key': 'myJobId/myProduct.zip',
                            },
                            'size': 50,
                            'filename': 'myProduct.zip',
                        }
                    ],
                    'browse_images': [
                        'https://myBucket.s3.myRegion.amazonaws.com/myJobId/myBrowse.png',
                        'https://myBucket.s3.myRegion.amazonaws.com/myJobId/myBrowse_rgb.png',
                    ],
                    'thumbnail_images': ['https://myBucket.s3.myRegion.amazonaws.com/myJobId/myThumbnail.png'],
                    'logs': [],
                }
            )


def test_get_files_netcdf_product(s3_stubber: Stubber):
    files = [
        {
            'Key': 'myJobId/myProduct.nc',
            'Size': 50,
        },
        {
            'Key': 'myJobId/myThumbnail.png',
            'Size': 5,
        },
        {
            'Key': 'myJobId/myBrowse.png',
            'Size': 10,
        },
    ]
    stub_list_files(s3_stubber, 'myJobId', 'myBucket', files)
    stub_bucket_head(s3_stubber, 'myBucket', 'myRegion')
    stub_get_object_tagging(s3_stubber, 'myBucket', 'myJobId/myProduct.nc', 'product')
    stub_expiration(s3_stubber, 'myBucket', 'myJobId/myProduct.nc')
    stub_bucket_head(s3_stubber, 'myBucket', 'myRegion')
    stub_get_object_tagging(s3_stubber, 'myBucket', 'myJobId/myThumbnail.png', 'amp_thumbnail')
    stub_bucket_head(s3_stubber, 'myBucket', 'myRegion')
    stub_get_object_tagging(s3_stubber, 'myBucket', 'myJobId/myBrowse.png', 'amp_browse')

    event = {'job_id': 'myJobId', 'bucket': 'myBucket', 'bucket_prefix': 'myJobId'}
    with patch('dynamo.jobs.get_job') as mock_get_job:
        with patch('dynamo.jobs.update_job') as mock_update_job:
            mock_get_job.return_value = {
                'job_id': 'myJobId',
                'bucket': 'myBucket',
                'bucket_prefix': 'myJobId',
            }
            get_files.lambda_handler(event, None)
            mock_update_job.assert_called_once_with(
                {
                    'job_id': 'myJobId',
                    'expiration_time': '2020-01-01T00:00:00+00:00',
                    'files': [
                        {
                            'url': 'https://myBucket.s3.myRegion.amazonaws.com/myJobId/myProduct.nc',
                            's3': {
                                'bucket': 'myBucket',
                                'key': 'myJobId/myProduct.nc',
                            },
                            'size': 50,
                            'filename': 'myProduct.nc',
                        }
                    ],
                    'browse_images': [
                        'https://myBucket.s3.myRegion.amazonaws.com/myJobId/myBrowse.png',
                    ],
                    'thumbnail_images': ['https://myBucket.s3.myRegion.amazonaws.com/myJobId/myThumbnail.png'],
                    'logs': [],
                }
            )


def test_get_files_failed_job(s3_stubber: Stubber):
    files = [
        {
            'Key': 'myJobId/myJobId.log',
            'Size': 10,
        },
    ]
    stub_list_files(s3_stubber, 'myJobId', 'myBucket', files)
    stub_bucket_head(s3_stubber, 'myBucket', 'myRegion')
    stub_get_object_tagging(s3_stubber, 'myBucket', 'myJobId/myJobId.log', 'log')
    stub_expiration(s3_stubber, 'myBucket', 'myJobId/myJobId.log')

    event = {'job_id': 'myJobId', 'bucket': 'myBucket', 'bucket_prefix': 'myJobId'}
    with patch('dynamo.jobs.get_job') as mock_get_job:
        with patch('dynamo.jobs.update_job') as mock_update_job:
            mock_get_job.return_value = {
                'job_id': 'myJobId',
                'bucket': 'myBucket',
                'bucket_prefix': 'myJobId',
            }
            get_files.lambda_handler(event, None)
            mock_update_job.assert_called_once_with(
                {
                    'job_id': 'myJobId',
                    'expiration_time': '2020-01-01T00:00:00+00:00',
                    'files': [],
                    'browse_images': [],
                    'thumbnail_images': [],
                    'logs': ['https://myBucket.s3.myRegion.amazonaws.com/myJobId/myJobId.log'],
                }
            )


def stub_get_stac_object(s3_stubber, bucket, key, stac_path):
    data = stac_path.read_bytes()
    s3_stubber.add_response(
        'get_object',
        {'Body': StreamingBody(io.BytesIO(data), len(data))},
        {'Bucket': bucket, 'Key': key},
    )


def test_get_stac_info(s3_stubber, stac_nisar_cv):
    stac_key = 'myJobId/nisar-cv-test-docker-container.stac.json'
    s3_objects: list[get_files.S3Object] = [
        {'Key': 'myJobId/NISAR_047_A_022_HHHH_20260629_20260723_CV.tif', 'Size': 100},
        {'Key': stac_key, 'Size': 2000},
    ]

    stub_get_stac_object(s3_stubber, 'myBucket', stac_key, stac_nisar_cv)

    stac_info = get_files.get_stac_info(s3_objects, 'myBucket')
    assert stac_info is not None
    stac_object, stac_item = stac_info
    assert stac_object == {'Key': 'myJobId/nisar-cv-test-docker-container.stac.json', 'Size': 2000}
    assert isinstance(stac_item, pystac.Item)
    assert stac_item.id == 'nisar-cv-test'


def test_get_stac_info_no_stac_file():
    s3_objects: list[get_files.S3Object] = [
        {'Key': 'myJobId/product.zip', 'Size': 100},
    ]

    assert get_files.get_stac_info(s3_objects, 'myBucket') is None


def test_get_stac_info_missing_extensions(s3_stubber, stac_nisar_cv):
    stac_dict = json.loads(stac_nisar_cv.read_text())
    stac_dict['stac_extensions'] = [stac_dict['stac_extensions'][0]]
    stac_nisar_cv.write_text(json.dumps(stac_dict))

    stac_key = 'myJobId/nisar-cv-test-docker-container.stac.json'
    s3_objects: list[get_files.S3Object] = [{'Key': stac_key, 'Size': 2000}]

    stub_get_stac_object(s3_stubber, 'myBucket', stac_key, stac_nisar_cv)

    assert get_files.get_stac_info(s3_objects, 'myBucket') is None


def test_get_stac_product(s3_stubber, stac_nisar_cv):
    bucket = 'myBucket'
    with Path.open(stac_nisar_cv) as stac_file:
        stac_item = pystac.Item.from_dict(json.load(stac_file))
    stac_object: get_files.S3Object = {'Key': 'test/nisar-cv-test.stac.json', 'Size': 4405}
    stac_product = get_files.get_stac_product(stac_item, stac_object['Size'], bucket)
    expected_stac_product = {
        'url': 'https://myBucket.s3.myRegion.amazonaws.com/test/nisar-cv-test.stac.json',
        's3': {'bucket': 'myBucket', 'key': 'test/nisar-cv-test.stac.json'},
        'size': 4405,
        'filename': 'nisar-cv-test.stac.json',
    }

    assert stac_product == expected_stac_product


def test_organize_files_stac(s3_stubber, stac_nisar_cv):
    with Path.open(stac_nisar_cv) as body:
        item = pystac.Item.from_dict(json.load(body))
    stac_object: get_files.S3Object = {'Key': 'test/nisar-cv-test.stac.json', 'Size': 4405}

    for _ in range(5):
        stub_bucket_head(s3_stubber, 'myBucket', 'myRegion')

    result = get_files.organize_files_stac(item, stac_object['Size'], 'myBucket')

    base = 'https://myBucket.s3.myRegion.amazonaws.com/test'
    prefix = 'NISAR_047_A_022_HHHH_20260629_20260723'

    def product(suffix: str, size: int, ext='.tif') -> get_files.ProductFile:
        filename = f'{prefix}_{suffix}{ext}'
        return {
            'url': f'{base}/{filename}',
            'size': size,
            'filename': filename,
            's3': {'bucket': 'myBucket', 'key': f'test/{filename}'},
        }

    expected: get_files.StacFiles = {
        'files': [
            {
                'url': f'{base}/nisar-cv-test.stac.json',
                'size': 4405,
                'filename': 'nisar-cv-test.stac.json',
                's3': {'bucket': 'myBucket', 'key': 'test/nisar-cv-test.stac.json'},
            },
            product('CV', 1238694),
            product('CV_100m', 43123),
            product('NVALID', 11632),
            product('WATER', 15194),
            product('CROP_100m', 3298),
        ],
        'browse_images': [
            f'{base}/{prefix}_CV_100m.tif',
            f'{base}/{prefix}_CROP_100m.tif',
        ],
        'thumbnail_images': [],
    }

    assert result == expected


def test_get_stac_info_itslive_skipped(s3_stubber, stac_itslive):
    stac_key = 'myJobId/itslive.stac.json'
    data_key = (
        'myJobId/LC08_L1GT_020121_20231013_20231102_02_T2_X_LC09_L1GT_020121_20231106_20231106_02_T2_G0120V02_P084.nc'
    )

    s3_objects: list[get_files.S3Object] = [
        {'Key': stac_key, 'Size': 20},
        {'Key': data_key, 'Size': 100},
    ]

    stub_get_stac_object(s3_stubber, 'myBucket', stac_key, stac_itslive)

    assert get_files.get_stac_info(s3_objects, 'myBucket') is None


def test_organize_files_stac_absolute_href(s3_stubber, stac_nisar_cv):

    stac_dict = json.loads(stac_nisar_cv.read_text())

    prefix = 'NISAR_047_A_022_HHHH_20260629_20260723'
    absolute_url = f'https://example.com/cdn/{prefix}_CV_100m.tif'
    stac_dict['assets']['Coefficient_of_Variation_100m']['href'] = absolute_url

    item = pystac.Item.from_dict(stac_dict)
    stac_object: get_files.S3Object = {'Key': 'test/nisar-cv-test.stac.json', 'Size': 4405}
    for _ in range(4):
        stub_bucket_head(s3_stubber, 'myBucket', 'myRegion')

    result = get_files.organize_files_stac(item, stac_object['Size'], 'myBucket')

    base = 'https://myBucket.s3.myRegion.amazonaws.com/test'

    urls_by_filename = {f['filename']: f['url'] for f in result['files']}

    assert urls_by_filename[f'{prefix}_CV_100m.tif'] == absolute_url
    assert result['browse_images'][0] == absolute_url

    # Relative hrefs are resolved through get_download_url
    assert urls_by_filename[f'{prefix}_CV.tif'] == f'{base}/{prefix}_CV.tif'
    assert result['browse_images'][1] == f'{base}/{prefix}_CROP_100m.tif'


def stub_nisar_cv_job(s3_stubber, stac_key):
    product_key = 'myJobId/NISAR_047_A_022_HHHH_20260629_20260723_CV.tif'
    files = [{'Key': product_key, 'Size': 1238694}, {'Key': stac_key, 'Size': 4405}]

    stub_list_files(s3_stubber, 'myJobId', 'myBucket', files)
    stub_bucket_head(s3_stubber, 'myBucket', 'myRegion')
    stub_get_object_tagging(s3_stubber, 'myBucket', product_key, 'product')
    stub_expiration(s3_stubber, 'myBucket', product_key)
    stub_bucket_head(s3_stubber, 'myBucket', 'myRegion')
    stub_get_object_tagging(s3_stubber, 'myBucket', stac_key, 'product')


def test_lambda_handler_raises_on_invalid_stac(s3_stubber, stac_nisar_cv):
    stac_dict = json.loads(stac_nisar_cv.read_text())
    stac_dict['links'] = [link for link in stac_dict['links'] if link['rel'] != 'alternate']
    stac_nisar_cv.write_text(json.dumps(stac_dict))

    stac_key = 'myJobId/nisar-cv-test.stac.json'
    stub_nisar_cv_job(s3_stubber, stac_key)
    stub_get_stac_object(s3_stubber, 'myBucket', stac_key, stac_nisar_cv)

    event = {'job_id': 'myJobId', 'bucket': 'myBucket', 'bucket_prefix': 'myJobId'}
    with patch('dynamo.jobs.update_job') as mock_update_job:
        with pytest.raises(ValueError, match=r"^STAC item has no link with rel 'alternate'\.$"):
            get_files.lambda_handler(event, None)
        mock_update_job.assert_not_called()


def test_lambda_handler_raises_on_stac_download_error(s3_stubber):
    stac_key = 'myJobId/nisar-cv-test.stac.json'
    stub_nisar_cv_job(s3_stubber, stac_key)
    s3_stubber.add_client_error(
        'get_object',
        service_error_code='SlowDown',
        expected_params={'Bucket': 'myBucket', 'Key': stac_key},
    )

    event = {'job_id': 'myJobId', 'bucket': 'myBucket', 'bucket_prefix': 'myJobId'}
    with patch('dynamo.jobs.update_job') as mock_update_job:
        with pytest.raises(ClientError, match=r'SlowDown'):
            get_files.lambda_handler(event, None)
        mock_update_job.assert_not_called()


@pytest.fixture
def stac_nisar_cv(tmp_path):
    asset_path = Path(__file__).parent / 'assets' / 'stac' / 'nisar-cv-test.stac.json'
    path = tmp_path / 'nisar-cv-test.stac.json'
    shutil.copy2(asset_path, path)

    return path


@pytest.fixture
def stac_itslive(tmp_path):
    asset_path = Path(__file__).parent / 'assets' / 'stac' / 'itslive.stac.json'
    path = tmp_path / 'itslive.stac.json'
    shutil.copy2(asset_path, path)

    return path

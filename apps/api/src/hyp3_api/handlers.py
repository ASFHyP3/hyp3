import json
import time
from http.client import responses
from uuid import uuid4

from flask import Request, Response, abort, jsonify, request

import dynamo
from dynamo.exceptions import (
    AccessCodeError,
    CustomPrefixForDefaultBucketError,
    InsufficientCreditsError,
    UnexpectedApplicationStatusError,
    UpdateJobForDifferentUserError,
    UpdateJobNotFoundError,
)
from hyp3_api import util
from hyp3_api.multi_burst_validation import MultiBurstValidationError
from hyp3_api.validation import CmrError, ValidationError, validate_files, validate_job_parameters, validate_jobs


def problem_format(status: int, message: str) -> Response:
    response = jsonify({'status': status, 'detail': message, 'title': responses[status], 'type': 'about:blank'})
    response.headers['Content-Type'] = 'application/problem+json'
    response.status_code = status
    return response


def _get_request_dict(request: Request) -> dict:
    """Retrieve and sanitize request dictionary from `/upload-job` form."""
    request_form = dict(request.form)
    allowed_params = ['job_type', 'name', 'bucket', 'bucket_prefix', 'job_parameters']

    # File params from other job types with files will be included in the request and need to be removed
    params = list(request_form.keys())
    for param in params:
        if param not in allowed_params:
            request_form.pop(param)

    request_form['job_parameters'] = json.loads(request_form['job_parameters'])

    return request_form


def post_upload_job(request: Request, user: str) -> dict:
    request_dict = _get_request_dict(request)
    request_dict['job_id'] = str(uuid4())
    try:
        validate_files(request)
        validate_job_parameters(request_dict)
        validate_jobs([request_dict])
    except CmrError as e:
        abort(problem_format(503, str(e)))
    except (ValidationError, MultiBurstValidationError) as e:
        abort(problem_format(400, str(e)))
    try:
        request_dict = dynamo.jobs.handle_content_bucket(request_dict)
        for file_param, file_obj in request.files.items():
            s3_uri = util.save_and_upload_to_s3(
                file_obj=file_obj, bucket=request_dict['bucket'], bucket_prefix=request_dict['bucket_prefix']
            )
            request_dict['job_parameters'][file_param] = s3_uri
        request_dict = dynamo.jobs.put_jobs(user, [request_dict])[0]
    except UnexpectedApplicationStatusError as e:
        abort(problem_format(403, str(e)))
    except InsufficientCreditsError as e:
        abort(problem_format(400, str(e)))
    except CustomPrefixForDefaultBucketError as e:
        abort(problem_format(400, str(e)))
    return request_dict


def post_jobs(body: dict, user: str) -> dict:
    print(body)
    try:
        validate_jobs(body['jobs'])
    except CmrError as e:
        abort(problem_format(503, str(e)))
    except (ValidationError, MultiBurstValidationError) as e:
        abort(problem_format(400, str(e)))
    try:
        body['jobs'] = dynamo.jobs.put_jobs(user, body['jobs'], dry_run=bool(body.get('validate_only')))
    except UnexpectedApplicationStatusError as e:
        abort(problem_format(403, str(e)))
    except InsufficientCreditsError as e:
        abort(problem_format(400, str(e)))
    except CustomPrefixForDefaultBucketError as e:
        abort(problem_format(400, str(e)))
    return body


def get_jobs(
    user: str,
    start: str | None = None,
    end: str | None = None,
    status_code: str | None = None,
    name: str | None = None,
    job_type: str | None = None,
    start_token: str | None = None,
) -> dict:
    try:
        start_key = util.deserialize(start_token) if start_token else None
    except util.TokenDeserializeError:
        abort(problem_format(400, 'Invalid start_token value'))
    jobs, last_evaluated_key = dynamo.jobs.query_jobs(user, start, end, status_code, name, job_type, start_key)
    payload: dict = {'jobs': jobs}
    if last_evaluated_key is not None:
        next_token = util.serialize(last_evaluated_key)
        payload['next'] = util.build_next_url(
            request.url, next_token, request.headers.get('X-Forwarded-Host'), request.root_path
        )
    return payload


def get_job_by_id(job_id: str) -> dict:
    job = dynamo.jobs.get_job(job_id)
    if job is None:
        abort(problem_format(404, f'job_id does not exist: {job_id}'))
    return job


def patch_job_by_id(body: dict, job_id: str, user: str) -> dict:
    return _patch_job(job_id, body['name'], user)


def patch_jobs(body: dict, user: str) -> None:
    job_ids = body['job_ids']
    name = body['name']

    if len(job_ids) == 0:
        abort(problem_format(400, 'Must provide at least one job ID'))

    # Max job IDs value is also documented in OpenAPI spec
    max_job_ids = 100
    if len(job_ids) > max_job_ids:
        abort(problem_format(400, f'Cannot update more than {max_job_ids} jobs'))

    for job_id in set(job_ids):
        _patch_job(job_id, name, user)


def _patch_job(job_id: str, name: str, user: str) -> dict:
    try:
        job = dynamo.jobs.update_job_for_user(job_id, name, user)
    except UpdateJobForDifferentUserError as e:
        abort(problem_format(403, str(e)))
    except UpdateJobNotFoundError as e:
        abort(problem_format(404, str(e)))
    return job


def patch_user(body: dict, user: str, edl_access_token: str) -> dict:
    print(body)
    try:
        user_record = dynamo.user.update_user(user, edl_access_token, body)
    except AccessCodeError as e:
        abort(problem_format(403, str(e)))
    except UnexpectedApplicationStatusError as e:
        abort(problem_format(403, str(e)))
    return _user_response(user_record)


def get_user(user: str) -> dict:
    user_record = dynamo.user.get_or_create_user(user)
    return _user_response(user_record)


def _user_response(user_record: dict) -> dict:
    # TODO: count this as jobs are submitted, not every time `/user` is queried
    job_names = _get_names_for_user(user_record['user_id'])
    payload = {key: user_record[key] for key in user_record if not key.startswith('_')}
    payload['job_names'] = job_names
    return payload


def _get_names_for_user(user: str) -> list[str]:
    jobs, next_key = dynamo.jobs.query_jobs(user)
    start = time.monotonic()
    while next_key is not None:
        new_jobs, next_key = dynamo.jobs.query_jobs(user, start_key=next_key)
        jobs.extend(new_jobs)
        if time.monotonic() - start > 10:
            break
    names = {job['name'] for job in jobs if 'name' in job}
    return sorted(list(names))


def get_bucket_policy(bucket_name: str) -> dict:
    account_arn = util.get_current_account_arn()
    # NOTE: Reflect any edits here in api-spec/openapi-spec.yml.j2 as well
    policy = {
        'Version': '2012-10-17',
        'Statement': [
            {
                'Sid': 'HyP3 bucket-level publish permissions',
                'Effect': 'Allow',
                'Principal': {
                    'AWS': f'{account_arn}',
                },
                'Action': [
                    's3:ListBucket',
                    's3:getBucketLocation',
                ],
                'Resource': f'arn:aws:s3:::{bucket_name}',
            },
            {
                'Sid': 'HyP3 object-level publish permissions',
                'Effect': 'Allow',
                'Principal': {
                    'AWS': f'{account_arn}',
                },
                'Action': [
                    's3:GetObject',
                    's3:GetObjectTagging',
                    's3:PutObject',
                    's3:PutObjectTagging',
                ],
                'Resource': f'arn:aws:s3:::{bucket_name}/*',
            },
        ],
    }
    return policy

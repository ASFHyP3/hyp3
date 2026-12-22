"""
manage STAC catalogs and collections and STAC items
"""
import pystac
import urllib.request
import urllib.error
import json
from pathlib import Path
import boto3


S3_CLIENT = boto3.client('s3')

def create_parquet_from_stac():
    raise NotImplementedError

def get_stac_object_s3_uri(stac_object: pystac.STACObject) -> str:
    for link in stac_object.links:
        if link.rel == 'alternate':
            return link.target
    raise ValueError(f'No link with rel "alternate" found. s3 uri could not be resolved.')

def update_stac_object_in_bucket(stac_object: pystac.STACObject):
    s3_uri = get_stac_object_s3_uri(stac_object)
    s3_path = Path(s3_uri.removeprefix('s3://'))
    bucket = s3_path.parts[0]
    key = Path('/'.join(s3_path.parts[1:]))
    stac_object.save_object(dest_href=key.name)
    S3_CLIENT.upload_file(key.name, bucket, object_name = key)

def add_child_to_stac_catalog_or_collection(child_catalog: pystac.Catalog, parent_catalog: pystac.Catalog):
    """
    add a child catalog or collection to a parent catalog or collection.
    """
    parent_catalog.add_child(child_catalog, set_parent=False)
    child_catalog.set_parent(parent_catalog)
    update_stac_object_in_bucket(child_catalog)
    update_stac_object_in_bucket(parent_catalog)

def add_item_to_stac_collection(item: pystac.Item, collection: pystac.Collection):
    """
    add an item to a STAC collection.
    """
    item_link = pystac.Link(rel = 'item', target = item.self_href)
    collection.add_link(item_link)
    print(item.to_dict())
    collection.update_extent_from_items()
    update_stac_object_in_bucket(collection)
    update_stac_object_in_bucket(item)

def add_catalog_to_stac_catalog_from_href(child_catalog_href: str, parent_catalog_href: str):
    """
    update STAC catalog with newly created STAC collection using the href of both objects.
    """
    child_catalog = pystac.Catalog.from_dict(load_json(child_catalog_href))
    parent_catalog = pystac.Catalog.from_dict(load_json(parent_catalog_href))
    add_child_to_stac_catalog_or_collection(child_catalog, parent_catalog)


def add_collection_to_stac_catalog_from_href(child_collection_href: str, parent_catalog_href: str):
    """
    update STAC catalog with newly created STAC collection using the href of both objects.
    """
    child_collection = pystac.Collection.from_dict(load_json(child_collection_href))
    parent_catalog = pystac.Catalog.from_dict(load_json(parent_catalog_href))
    add_child_to_stac_catalog_or_collection(child_collection, parent_catalog)

def add_item_to_stac_collection_from_href(stac_item_href: str, stac_collection_href: str):
    """
    add STAC item to STAC collection using the href of both objects.
    """
    item = pystac.Item.from_dict(load_json(stac_item_href))
    collection = pystac.Collection.from_dict(load_json(stac_collection_href))
    add_item_to_stac_collection(item, collection)

def get_stac_href_from_job_dict(job_dict: dict) -> str | None:
    job_files_dict: dict = job_dict['files']
    for file in job_files_dict.values():
        if file['filename'].endswith('.stac.json'):
            return file['url']
    return None

def update_stac_item_with_job_parameters(job_href: str):
    """
    add job parameters to STAC item.
    """
    job_dict = load_json(job_href)
    stac_href = get_stac_href_from_job_dict(job_dict)
    if stac_href is None:
        raise ValueError('No STAC item found in job JSON!')
    stac_item = pystac.Item.from_dict(load_json(stac_href))
    stac_item.properties['job_parameters'] = job_dict['job_parameters']
    update_stac_object_in_bucket(stac_item)

def load_json_from_url(json_url: str) -> dict:
    """
    load a JSON file from a url.
    """
    print(f'json_url: {json_url}')
    with urllib.request.urlopen(json_url) as response:
        return json.load(response)



def load_json_from_s3(json_s3_uri: str) -> dict:
    """
    load a JSON file from an s3 bucket.
    """
    s3_path = Path(json_s3_uri.removeprefix('s3://'))
    bucket = str(s3_path.parts[0])
    key = str(Path(*s3_path.parts[1:]))
    print(f"bucket: {bucket}")
    print(f"key: {key}")
    body = S3_CLIENT.get_object(Bucket = bucket, Key = key)['Body']
    return json.load(body)

def load_json_from_file(json_path_string: str) -> dict:
    with Path(json_path_string).open() as body:
        return json.load(body)

def load_json(json_location: str) -> dict:
    if json_location.startswith('https://'):
        return load_json_from_url(json_location)
    elif json_location.startswith('s3://'):
        return  load_json_from_s3(json_location)
    else:
        return load_json_from_file(json_location)
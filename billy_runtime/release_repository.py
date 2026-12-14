"""Authoritative GitHub release source shared by discovery and updater."""
import os
import re
from pathlib import Path

from dotenv import dotenv_values


DEFAULT_REPOSITORY = 'paulplpl/billy-b-assistant'
_REPOSITORY = re.compile(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}')


def update_repository(values=None):
    values = os.environ if values is None else values
    repo = str(values.get('UPDATE_REPOSITORY', DEFAULT_REPOSITORY)).strip()
    if not _REPOSITORY.fullmatch(repo) or repo.split('/')[1] in {'.', '..'}:
        raise ValueError('UPDATE_REPOSITORY must be a GitHub owner/repository')
    return repo


def installation_repository(root):
    """The detached updater does not inherit the web worker's dotenv settings."""
    path = Path(root) / '.env'
    return update_repository(dotenv_values(path) if path.is_file() else {})


def origin_repository(url):
    match = re.fullmatch(
        r'(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)'
        r'([A-Za-z0-9-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?',
        str(url).strip(), re.IGNORECASE,
    )
    if not match:
        raise ValueError('Git origin is not a supported GitHub repository URL')
    return update_repository({'UPDATE_REPOSITORY': match[1]})


def verify_origin(repository, url):
    if origin_repository(url).lower() != repository.lower():
        raise ValueError('Git origin does not match UPDATE_REPOSITORY; current software retained')


def advertised_commit(output, ref):
    """For annotated tags use the remote's peeled commit, otherwise the tag SHA."""
    advertised = {}
    for line in output.splitlines():
        fields = line.split()
        if len(fields) == 2 and fields[1] in {ref, ref + '^{}'}:
            sha, name = fields
            if not re.fullmatch(r'[a-f0-9]{40}', sha) or name in advertised:
                raise ValueError('Invalid remote release identity')
            advertised[name] = sha
    if ref not in advertised:
        raise ValueError('Release tag is absent from the authoritative repository')
    return advertised.get(ref + '^{}', advertised[ref])

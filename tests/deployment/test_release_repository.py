import pytest
from billy_runtime.configuration import ConfigError, validate
from billy_runtime.release_repository import (
    advertised_commit, installation_repository, origin_repository,
    update_repository, verify_origin,
)


@pytest.mark.parametrize('url', [
    'https://github.com/paulplpl/billy-b-assistant.git',
    'https://github.com/paulplpl/billy-b-assistant',
    'git@github.com:paulplpl/billy-b-assistant.git',
    'ssh://git@github.com/paulplpl/billy-b-assistant.git',
])
def test_origin_identity(url):
    assert origin_repository(url) == 'paulplpl/billy-b-assistant'
    verify_origin('paulplpl/billy-b-assistant', url)


@pytest.mark.parametrize('url', [
    'https://github.com.evil.invalid/paulplpl/billy-b-assistant.git',
    'https://github.com/Thokoop/billy-b-assistant.git',
    'https://user:secret@github.com/paulplpl/billy-b-assistant.git',
])
def test_wrong_origin(url):
    with pytest.raises(ValueError):
        verify_origin('paulplpl/billy-b-assistant', url)


@pytest.mark.parametrize('repo', ['', 'https://github.com/a/b', 'a/../b', 'a/..'])
def test_invalid_repository(repo):
    with pytest.raises(ValueError):
        update_repository({'UPDATE_REPOSITORY': repo})
    with pytest.raises(ConfigError):
        validate(f'UPDATE_REPOSITORY={repo}\n')


def test_persistent_repository(tmp_path):
    assert installation_repository(tmp_path) == 'paulplpl/billy-b-assistant'
    (tmp_path / '.env').write_text('UPDATE_REPOSITORY=example/fork\n')
    assert installation_repository(tmp_path) == 'example/fork'


def test_remote_tag_identity():
    ref = 'refs/tags/v3.0.0'
    assert advertised_commit('a'*40 + '\t' + ref, ref) == 'a'*40
    assert advertised_commit('a'*40 + '\t' + ref + '\n' +
                             'b'*40 + '\t' + ref + '^{}', ref) == 'b'*40
    with pytest.raises(ValueError):
        advertised_commit('', ref)

"""D-DEP-005: actual registry generation must preserve strict Git cleanliness."""

import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def git(root, *args):
    return subprocess.run(
        ['git', *args], cwd=root, check=True, capture_output=True, text=True,
    ).stdout.strip()


def test_generated_news_sources_are_ignored_but_unrelated_files_are_not(
    tmp_path, isolated,
):
    root = tmp_path / 'installation'
    root.mkdir()
    git(root, 'init', '-q')
    (root / '.gitignore').write_bytes((REPO / '.gitignore').read_bytes())
    git(root, 'add', '.gitignore')
    git(root, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
        '-c', 'commit.gpgsign=false', 'commit', '-qm', 'synthetic baseline')

    # Match the real application's config.ROOT_DIR = str(INSTALL_ROOT)
    # without importing hardware or the owner's installation.
    isolated.config.ROOT_DIR = str(root)
    news = isolated.load('news_manager')
    assert news.NEWS_SOURCES_PATH == root / 'news_sources.json'
    assert news.load_news_sources() == news.get_default_sources()
    assert news.NEWS_SOURCES_PATH.is_file()
    assert git(root, 'check-ignore', '--', 'news_sources.json') == 'news_sources.json'
    assert git(root, 'status', '--porcelain', '--untracked-files=all') == ''

    custom = [{'id': 'synthetic', 'name': 'Example',
               'url': 'https://example.invalid/feed', 'topics': ['general']}]
    assert news.save_news_sources(custom) == custom
    assert news.load_news_sources() == custom
    assert git(root, 'status', '--porcelain', '--untracked-files=all') == ''

    # Do not hide arbitrary files or similarly named files in subdirectories.
    (root / 'unrelated.json').write_text('{}')
    (root / 'nested').mkdir()
    (root / 'nested/news_sources.json').write_text('{}')
    assert set(git(root, 'status', '--porcelain', '--untracked-files=all').splitlines()) == {
        '?? unrelated.json', '?? nested/news_sources.json',
    }

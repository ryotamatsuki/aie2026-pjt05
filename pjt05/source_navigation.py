"""Reviewed official-page sections for the bundled material."""
from urllib.parse import urlsplit

# Register only identifiable sections. Other sources still have their page links.
SECTIONS = {
    'https://git-scm.com/docs/git-switch': ('https://git-scm.com/docs/git-switch#_description', 'DESCRIPTION'),
    'https://git-scm.com/docs/git-push': ('https://git-scm.com/docs/git-push#_description', 'DESCRIPTION'),
    'https://git-scm.com/docs/gitignore': ('https://git-scm.com/docs/gitignore#_description', 'DESCRIPTION'),
    'https://docs.github.com/en/get-started/using-github/github-flow': (
        'https://docs.github.com/en/get-started/using-github/github-flow#following-github-flow', 'Following GitHub flow'),
    'https://docs.github.com/en/pull-requests/reference/forks': (
        'https://docs.github.com/en/pull-requests/reference/forks#what-makes-forks-distinct-from-branches',
        'What makes forks distinct from branches'),
    'https://developers.openai.com/api/docs/guides/conversation-state': (
        'https://developers.openai.com/api/docs/guides/conversation-state#manually-manage-conversation-state',
        'Manually manage conversation state'),
    'https://www.anthropic.com/research/building-effective-agents': (
        'https://www.anthropic.com/research/building-effective-agents#building-blocks-workflows-and-agents',
        'Building blocks, workflows, and agents'),
}


def section(source):
    url = source.get('url', '')
    registered = SECTIONS.get(url)
    if registered:
        return registered
    try:
        anchor = urlsplit(url)
    except ValueError:
        return None
    if anchor.scheme == 'https' and anchor.hostname and anchor.username is None and anchor.fragment:
        return url, source.get('locator') or '原資料の指定箇所'
    return None

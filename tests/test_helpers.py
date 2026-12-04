from app.main import repo_parts, protect_markdown, restore

def test_repo_parts():
    assert repo_parts("https://github.com/openai/openai-python") == ("openai", "openai-python")

def test_markdown_protection():
    source = "# Title\n\n```py\nprint('hello')\n```\n\nUse `foo()` at https://example.com"
    protected, tokens = protect_markdown(source)
    assert "print('hello')" not in protected
    assert "https://example.com" not in protected
    assert restore(protected, tokens) == source

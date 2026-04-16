# Contributing to AI Video Agent v6

Thank you for your interest in contributing! This document provides guidelines and instructions for contributing to the project.

## Code of Conduct

Be respectful, inclusive, and collaborative. We're building a community where everyone feels welcome.

## Getting Started

1. **Fork the repository** on GitHub
2. **Clone your fork** locally:
   ```bash
   git clone https://github.com/YOUR_USERNAME/AI_Video_Agent_v6.git
   cd AI_Video_Agent_v6
   ```

3. **Create a feature branch**:
   ```bash
   git checkout -b feature/your-feature-name
   ```

4. **Set up development environment**:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   pip install -r requirements.txt
   pip install pytest flake8 black
   ```

## Development Workflow

### Making Changes

1. Make your changes in the feature branch
2. Test your changes thoroughly:
   ```bash
   python -m pytest tests/
   ```

3. Ensure code quality:
   ```bash
   flake8 ai_video_agent
   black ai_video_agent
   ```

4. Commit with clear messages:
   ```bash
   git commit -m "feat: Add feature description"
   git commit -m "fix: Fix issue description"
   git commit -m "docs: Update documentation"
   ```

### Commit Message Format

Follow conventional commits:
- `feat:` - New feature
- `fix:` - Bug fix
- `docs:` - Documentation changes
- `style:` - Code style (formatting, missing semicolons, etc.)
- `refactor:` - Code refactoring without feature/fix changes
- `perf:` - Performance improvements
- `test:` - Adding or updating tests
- `chore:` - Build process, dependencies, tooling

**Example:**
```
feat: Add multi-language support for video generation

- Support for English, Spanish, French, and German
- New language configuration in client profiles
- Updated story validator for language-specific rules
```

## Pull Request Process

1. **Update the README.md** if you're adding new features
2. **Add tests** for new functionality
3. **Ensure all tests pass**:
   ```bash
   python -m pytest
   ```

4. **Create a Pull Request** with:
   - Clear title describing the change
   - Description of what changed and why
   - Reference any related issues (#123)
   - Screenshots/videos for UI changes

5. **PR Title Format**:
   ```
   [Type] Brief description
   
   Examples:
   [Feature] Add web dashboard for video management
   [Fix] Correct memory system JSON parsing
   [Docs] Add API documentation
   ```

## Areas for Contribution

### High Priority
- [ ] Web dashboard interface
- [ ] Advanced analytics visualization
- [ ] Additional platform integrations (TikTok, Instagram Reels, Threads)
- [ ] Cloud deployment templates (AWS, GCP, Azure)

### Medium Priority
- [ ] Unit test coverage expansion
- [ ] Docker containerization
- [ ] API endpoint documentation
- [ ] Performance optimization

### Documentation
- [ ] API documentation
- [ ] Deployment guides
- [ ] Troubleshooting guides
- [ ] Video tutorials

## Bug Reports

If you find a bug:

1. **Search existing issues** to avoid duplicates
2. **Create a new issue** with:
   - Clear title
   - Steps to reproduce
   - Expected behavior
   - Actual behavior
   - Python version and OS
   - Relevant logs/error messages

**Example:**
```markdown
## Bug: Video generation fails with specific client profiles

### Steps to Reproduce
1. Create client profile with custom fonts
2. Run daily scheduler
3. Check memory/failed_patterns.json

### Expected
Video should generate successfully

### Actual
FileNotFoundError in image_generator.py line 45

### Environment
- Python 3.10
- Windows 11
- AI Video Agent v6.0
```

## Feature Requests

Have an idea? Create an issue with:
- Clear title
- Why this feature would be useful
- Proposed implementation (if you have ideas)
- Any alternatives considered

## Review Process

1. Maintainers will review your PR
2. Changes may be requested
3. Once approved, your PR will be merged
4. You'll be added to contributors list

## Code Standards

### Style Guide
- Follow PEP 8
- Use meaningful variable names
- Add docstrings to functions and classes:

```python
def generate_video(client_profile, content_spec):
    """
    Generate a video for the specified client.
    
    Args:
        client_profile (dict): Client configuration and preferences
        content_spec (dict): Content specifications including story, length, style
    
    Returns:
        dict: Generated video metadata including file path and duration
    
    Raises:
        ValueError: If content_spec is missing required fields
        FileNotFoundError: If output directory doesn't exist
    """
    pass
```

### File Organization
- Group related functions together
- Keep files focused on single responsibility
- Use clear, descriptive names
- Comment complex logic

### Testing
- Write tests for new features
- Maintain or improve test coverage
- Use descriptive test names:

```python
def test_memory_system_learns_successful_pattern():
    # Test implementation
    pass
```

## Documentation

- Update README.md for user-facing changes
- Add docstrings for code changes
- Include examples for new features
- Update API documentation

## Local Testing

Before submitting:

```bash
# Install dev dependencies
pip install -r requirements.txt
pip install pytest pytest-cov flake8 black

# Run linter
flake8 ai_video_agent

# Format code
black ai_video_agent

# Run tests
pytest tests/ -v

# Check coverage
pytest --cov=ai_video_agent tests/
```

## Useful Resources

- [GitHub Flow Guide](https://guides.github.com/introduction/flow/)
- [Conventional Commits](https://www.conventionalcommits.org/)
- [PEP 8 Style Guide](https://pep8.org/)
- [Project Documentation](./docs/)

## Questions?

- Open an issue with the `question` label
- Check existing issues and discussions
- Review the README.md and documentation

## Recognition

Contributors will be:
- Added to the CONTRIBUTORS.md file
- Credited in release notes
- Recognized in project documentation

Thank you for contributing! 🎉

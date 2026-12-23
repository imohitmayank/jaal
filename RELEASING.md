# Releasing Jaal

Creating a GitHub release runs [`build_and_publish.yml`](.github/workflows/build_and_publish.yml), which builds the package and uploads it to [PyPI](https://pypi.org/project/jaal/).

## Steps

1. Merge everything which should be in the release into `main`, and check that it works. If there is a `tests` folder, run `python -m pytest`.
2. Update `__version__` in `jaal/__init__.py` on `main` (`setup.py` reads it from there). PyPI never accepts the same version twice, so it has to be a new one.
3. [Create a GitHub release](https://github.com/imohitmayank/jaal/releases/new) with the tag `v<version>` (like `v0.2.0`) and `main` as the target. In the notes, list the changes, and first of all any breaking or security ones.
4. Wait for the run in the [Actions tab](https://github.com/imohitmayank/jaal/actions) to pass.
5. Check the new version in a clean virtual environment:

    ```bash
    pip install -U jaal
    pip show jaal
    ```

Publishing to PyPI does not update any server where Jaal is hosted. Those have to be updated separately.

## If the upload fails

- **403 / invalid authentication:** the `PYPI_API_TOKEN` secret is missing or no longer valid. Create a new token on PyPI, save it in the repository under Settings > Secrets and variables > Actions, and re-run the job.
- **File already exists:** this version is already on PyPI. Update the version on `main` and create a new release.

## Security releases

- Say in the release notes that it is a security fix, and credit the reporter.
- Consider [yanking](https://docs.pypi.org/project-management/yanking/) the affected versions on PyPI, and publishing a [security advisory](https://github.com/imohitmayank/jaal/security/advisories) so that users are alerted.

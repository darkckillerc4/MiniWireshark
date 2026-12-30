# Publishing to PyPI

This lets people install MiniWireshark with `pipx install miniwireshark`. Nothing is published until you do the steps below.

## One-time setup

1. Create a free account on [pypi.org](https://pypi.org/account/register/) and turn on two-factor authentication.
2. Under **Account settings → Publishing**, add a *pending publisher* with these values:

   | Field | Value |
   | --- | --- |
   | PyPI project name | `miniwireshark` |
   | Owner | `darkckillerc4` |
   | Repository name | `MiniWireshark` |
   | Workflow name | `publish-pypi.yml` |
   | Environment name | `pypi` |

3. In this repository, under **Settings → Environments**, create an environment called `pypi`.

No password or token is stored: PyPI trusts this workflow directly.

## Each release

On the **Actions** tab, open **Publish to PyPI**, choose **Run workflow** and type the release tag, for example `v5.3.4`. The package is built from the `miniwireshark.py` of that tag.

A version can be uploaded to PyPI only once. After the first upload, add `pipx install miniwireshark` to the download section of the README.

## Good to know

- "Wireshark" is a registered trademark. The project is not affiliated with it, and the name could be challenged.
- The `miniwireshark` command keeps data and settings in your per-user folder, not beside the script.
- Update a pip install with `pipx upgrade miniwireshark`. Leave the app's own *Offer to install updates* setting off.

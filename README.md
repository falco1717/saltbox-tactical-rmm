# Tactical RMM for Saltbox

Installs [Tactical RMM](https://docs.tacticalrmm.com/) on a [Saltbox](https://docs.saltbox.dev/) server, the way Saltbox installs its own apps. It is an Ansible role in the format of [Sandbox](https://github.com/saltyorg/Sandbox), and you install it with `sb`.

This is a community project. It is not part of Saltbox or Sandbox, and they do not support it.

## Before you start

* A working Saltbox, updated with `sudo sb update`.
* The addresses `rmm`, `api` and `mesh` on your domain have to be free. You can choose others below.
* Saltbox creates the DNS records if it manages your DNS. If not, create the three yourself. The Cloudflare proxy (orange cloud) has to be off for them.
* A server with about 4 GB of free memory, and a processor with AVX for MongoDB.
* Your Saltbox password is used for the first login, and cannot have spaces, quotes, backslashes or `* ? [ ]`. If it does, set another password below.

## Install

Saltbox runs apps from outside its own repositories with [saltbox_mod](https://docs.saltbox.dev/reference/modules/saltbox_mod/), and this repository can take its place. If you already use saltbox_mod for your own roles, follow the next section instead.

1. Add this to `/srv/git/saltbox/inventories/host_vars/localhost.yml`:

   ```yaml
   saltbox_mod_repo: "https://github.com/falco1717/saltbox-tactical-rmm.git"
   saltbox_mod_branch: "main"
   ```

2. Run:

   ```shell
   sb install saltbox-mod
   sb install mod-tactical-rmm
   ```

The first install takes 5 to 15 minutes. Then open `https://rmm.yourdomain.com` and log in with your Saltbox username and password. Tactical RMM asks you to set up two-factor login the first time.

### If you already use saltbox_mod

```shell
git clone https://github.com/falco1717/saltbox-tactical-rmm.git ~/saltbox-tactical-rmm
cp -r ~/saltbox-tactical-rmm/roles/tactical_rmm* /opt/saltbox_mod/roles/
```

Then copy the lines with `tactical_rmm` from this repository's `saltbox_mod.yml` into yours, and the `[saltbox_role_defaults]` section from its `ansible.cfg`. Run `sb install mod-tactical-rmm`.

## Settings

Put settings in `/srv/git/saltbox/inventories/host_vars/localhost.yml`, never in the role itself, and run `sb install mod-tactical-rmm` again.

| Setting | Default | |
| --- | --- | --- |
| `tactical_rmm_role_web_subdomain` | `rmm` | Address of the dashboard |
| `tactical_rmm_api_role_web_subdomain` | `api` | Address of the API. Agents keep it, so choose it before you install any |
| `tactical_rmm_mesh_role_web_subdomain` | `mesh` | Address of MeshCentral. Agents keep it too |
| `tactical_rmm_role_admin_user`, `tactical_rmm_role_admin_password` | Saltbox login | First login of Tactical RMM |
| `tactical_rmm_role_mesh_user`, `tactical_rmm_role_mesh_password` | Saltbox login | First login of MeshCentral |
| `tactical_rmm_role_docker_image_tag` | `latest` | Tactical RMM version, for example `1.6.1` |
| `tactical_rmm_role_mesh_persistent_config` | `0` | Set to `1` to keep your own changes to MeshCentral's config.json |
| `tactical_rmm_role_disable_web_terminal`, `tactical_rmm_role_disable_server_scripts` | `False` | Set to `True` to turn these off |

Mail for MeshCentral goes in `tactical_rmm_mesh_role_docker_envs_custom`, with `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, `SMTP_USER`, `SMTP_PASS` and `SMTP_TLS`. All other settings are in `roles/*/defaults/main.yml`.

## Updates

Back up first, because Tactical RMM cannot go back to an older version. Then run the install again:

```shell
sb install mod-tactical-rmm
```

That gets the newest Tactical RMM and keeps your data. Tactical RMM is down for a few minutes. To update the role itself first: `git -C /opt/saltbox_mod pull`.

## Backup

All data is in `/opt/tactical-rmm`, so the Saltbox backup includes it. The generated database passwords are in `/opt/saltbox/tactical_rmm.ini`, and are in the backup as well.

## How it works

| Container | What it does |
| --- | --- |
| `tactical-rmm` | Dashboard |
| `tactical-rmm-api` | nginx, in front of the API and the agent connections |
| `tactical-rmm-mesh` | MeshCentral |
| `tactical-rmm-backend`, `-websockets`, `-celery`, `-celerybeat`, `-nats` | Tactical RMM itself |
| `tactical-rmm-postgres`, `-redis`, `-mongodb` | Databases, from Saltbox's own roles |

Traefik handles the certificates and is the only way in. No container opens a port on the server. During an install, `tactical-rmm-init` updates the database and is then removed.

If Traefik gets another internal address, MeshCentral logs that address for visitors until you restart it with `docker restart tactical-rmm-mesh`.

## Coming from the Docker Compose install

This does not take over the data of [tactical-rmm-saltbox](https://github.com/falco1717/tactical-rmm-saltbox), and stops without changing anything when it finds that install.

## Testing

Every change installs Saltbox on a new server, then Tactical RMM both ways (saltbox_mod and Sandbox), runs `tests/check.sh`, installs again as an update, and tests again. It also passes the checks that Sandbox runs on pull requests. The test server has no real domain, so DNS records, real certificates and real agents are not tested there.

To add the roles to a Sandbox checkout: `python3 scripts/add-to-sandbox.py /opt/sandbox`.

## License

[GPL-3.0](LICENSE.md), like Saltbox. Tactical RMM has [its own license](https://license.tacticalrmm.com/).

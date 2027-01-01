# Tactical RMM for Saltbox

Installs [Tactical RMM](https://docs.tacticalrmm.com/), and [RustDesk](https://rustdesk.com/) if you want it, on a [Saltbox](https://docs.saltbox.dev/) server, the way Saltbox installs its own apps. It uses Ansible roles in the format of [Sandbox](https://github.com/saltyorg/Sandbox), and you install it with `sb`.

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
cp -r ~/saltbox-tactical-rmm/roles/* /opt/saltbox_mod/roles/
```

Then copy the lines with `tactical_rmm` and `rustdesk` from this repository's `saltbox_mod.yml` into yours, and the `[saltbox_role_defaults]` section from its `ansible.cfg`. Run `sb install mod-tactical-rmm`.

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

## RustDesk

RustDesk is off by default. With it on, you get your own RustDesk server, and Tactical RMM can install RustDesk on your Windows computers and open it for you.

1. Add this to `/srv/git/saltbox/inventories/host_vars/localhost.yml`, and run `sb install mod-tactical-rmm`:

   ```yaml
   tactical_rmm_role_rustdesk_enabled: true
   ```

2. Open TCP ports 21115 to 21117 and UDP port 21116 on your router and firewall, to this server. RustDesk cannot go through Traefik.
3. Install the [RustDesk app](https://github.com/rustdesk/rustdesk/releases/latest) on your own computer. The install ends with the ID server, relay server and key to enter there, under Settings > Network.
4. In Tactical RMM, open Settings > Automation Manager. Assign the policy `RustDesk` to the clients, sites or computers you choose.

The policy installs RustDesk at 12:00 each day, computer time, and sets a password at 12:20. To get it sooner, run the two tasks by hand on the Tasks tab of the computer, the install first. Then right-click the computer and choose Run URL Action > RustDesk, File Transfer or Terminal.

Good to know:

* The ID and password of each computer are in its custom fields `rustdeskid` and `rustdeskpwd`, and everyone who can see the computer in Tactical RMM can read them. To choose a password yourself, change that field. The next run of the task sets it.
* The policy moves a RustDesk that is already on the computer to this server, and replaces its password.
* Installs update the two scripts, so copy them if you want changes. The fields, actions and policy are only created once.
* RustDesk's key is in `/opt/rustdesk`. Keep it: with a new key, every computer has to be set up again.
* Turning the setting off does not remove RustDesk. For that, run `docker rm -f rustdesk rustdesk-relay`, and take the policy off your computers.

| Setting | Default | |
| --- | --- | --- |
| `rustdesk_role_web_subdomain` | `rustdesk` | Address of RustDesk. The Cloudflare proxy has to be off for it |
| `rustdesk_role_port` | `21116` | The middle one of the three ports |
| `rustdesk_role_server` | the address above | What computers connect to, for example a local IP address for a test at home |
| `tactical_rmm_role_rustdesk_client_version` | `1.5.5` | The RustDesk app that is installed. Change the two `tactical_rmm_role_rustdesk_client_sha256_` settings with it |

To get only the RustDesk server, without Tactical RMM: `sb install mod-rustdesk`.

## Updates

Back up first, because Tactical RMM cannot go back to an older version. Then run the install again:

```shell
sb install mod-tactical-rmm
```

That gets the newest Tactical RMM and keeps your data. Tactical RMM is down for a few minutes. To update the role itself first: `git -C /opt/saltbox_mod pull`.

## Backup

All data is in `/opt/tactical-rmm`, so the Saltbox backup includes it. RustDesk's is in `/opt/rustdesk`. The generated database passwords are in `/opt/saltbox/tactical_rmm.ini`, and are in the backup as well.

## How it works

| Container | What it does |
| --- | --- |
| `tactical-rmm` | Dashboard |
| `tactical-rmm-api` | nginx, in front of the API and the agent connections |
| `tactical-rmm-mesh` | MeshCentral |
| `tactical-rmm-backend`, `-websockets`, `-celery`, `-celerybeat`, `-nats` | Tactical RMM itself |
| `tactical-rmm-postgres`, `-redis`, `-mongodb` | Databases, from Saltbox's own roles |
| `rustdesk`, `rustdesk-relay` | RustDesk, if it is on |

Traefik handles the certificates and is the only way in. Only RustDesk opens ports on the server. During an install, `tactical-rmm-init` updates the database and is then removed.

If Traefik gets another internal address, MeshCentral logs that address for visitors until you restart it with `docker restart tactical-rmm-mesh`.

## Coming from the Docker Compose install

This does not take over the data of [tactical-rmm-saltbox](https://github.com/falco1717/tactical-rmm-saltbox), and stops without changing anything when it finds that install.

## Testing

Every change installs Saltbox on a new server, then Tactical RMM both ways (saltbox_mod and Sandbox), runs `tests/check.sh`, installs again as an update, and tests again. The RustDesk server is tested with the messages of the RustDesk app, and the scripts for Windows run on a Windows computer. It also passes the checks that Sandbox runs on pull requests. The test server has no real domain, so DNS records, real certificates, real agents and a real RustDesk session are not tested there.

To add the roles to a Sandbox checkout: `python3 scripts/add-to-sandbox.py /opt/sandbox`.

## License

[GPL-3.0](LICENSE.md), like Saltbox. Tactical RMM has [its own license](https://license.tacticalrmm.com/).

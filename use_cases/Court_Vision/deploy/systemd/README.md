# deploy/systemd

The "by hand" variant of the EC2 deployment ([deploy/README.md](../README.md)):
the stack as five systemd services on the instance itself, with no
container. `deploy/ec2-setup.sh` builds everything and installs these
units; Caddy runs under its own unit with [`deploy/Caddyfile`](../Caddyfile).

| Unit | Process | Listens on |
| --- | --- | --- |
| `ft-relay.service` | Signaling relay, `node mock-websocket.js` in `js/` | `127.0.0.1:8080` |
| `ft-backend.service` | Live detection backend, `cpp/build/follow_through_webrtc`; STUN and relay address set by environment | UDP (WebRTC) |
| `ft-api.service` | Spring Boot API jar; reads `/etc/followthrough/api.env` (JWT secret, public origin). Sets no processing engine, so uploads use the stub processor | `:8082/api/v1` |
| `ft-web.service` | Web app, `node .output/server/index.mjs` | `127.0.0.1:3000` |
| `ft-tunnel.service` | Cloudflare quick tunnel to Caddy on port 80 | outbound only |

The paths assume the repository is cloned at `/home/ubuntu/followthrough`
and the KVS WebRTC SDK at `/home/ubuntu/kvs-webrtc-sdk`.

## Use

```bash
bash ~/followthrough/deploy/ec2-setup.sh            # installs, builds, copies and enables the units
sudo ~/followthrough/deploy/set-public-origin.sh    # after every tunnel restart
sudo systemctl status ft-relay ft-backend ft-api ft-web ft-tunnel caddy
journalctl -u ft-backend -f
```

To install a unit by hand: `sudo cp deploy/systemd/ft-*.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now ft-relay ft-backend ft-api ft-web ft-tunnel`.

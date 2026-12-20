import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_backend_starts_independent_mediamtx_state_monitor():
    server = _read("lite_server.py")
    assert "from src.stream_state_monitor import MediaMTXStateMonitor" in server
    assert "_stream_state_monitor = build_stream_state_monitor()" in server
    assert "_stream_state_monitor.start()" in server
    assert "_stream_state_monitor.stop()" in server


def test_mediamtx_webhooks_are_backend_only_and_have_a_fallback_api():
    config = _read("deployment/mediamtx.yml")
    assert "api: yes" in config
    assert "apiAddress: :9997" in config
    assert "runOnAvailable:" in config
    assert "runOnUnavailable:" in config
    # Deprecated aliases of the two hooks above.
    assert "runOnReady:" not in config
    assert "runOnNotReady:" not in config
    assert "http://app:8000/cameras/state" in config


def test_mediamtx_keeps_publishers_through_short_uplink_stalls():
    config = _read("deployment/mediamtx.yml")
    env_example = _read(".env.example")
    assert "\nreadTimeout: 20s\n" in config
    assert "MEDIAMTX_READ_TIMEOUT_SECONDS=20" in env_example


def test_mediamtx_config_folder_is_mounted_not_the_single_file():
    compose = _read("docker-compose.yml")
    assert "./deployment:/config:ro" in compose
    assert 'command: ["/config/mediamtx.yml"]' in compose
    assert "./deployment/mediamtx.yml:/mediamtx.yml" not in compose


def test_mediamtx_runtime_contains_curl_for_webhooks():
    dockerfile = _read("deployment/Dockerfile.mediamtx")
    compose = _read("docker-compose.yml")
    assert "apk add --no-cache curl" in dockerfile
    assert "dockerfile: deployment/Dockerfile.mediamtx" in compose
    assert "http://127.0.0.1:9997/v3/paths/list" in compose


def test_frontend_is_not_allowed_to_mutate_camera_availability():
    dashboard = _read("lite_dashboard.html")
    assert 'fetch("/cameras"' in dashboard
    assert 'fetch("/cameras/state"' not in dashboard


def test_ui_deployment_never_recreates_mediamtx():
    deploy_script = _read("scripts/deploy_ui_safe.sh")
    assert "docker compose build app" in deploy_script
    assert "docker compose up -d --no-deps app" in deploy_script
    assert "mediamtx_container_after" in deploy_script
    assert "mediamtx_container_before" in deploy_script
    assert "docker compose up -d mediamtx" not in deploy_script


# --- Role-based access and protection of video feeds: file reads only, run by the CI job ---

def test_nginx_checks_login_before_hls_and_webrtc_in_both_server_blocks():
    nginx = _read("deployment/nginx.conf")
    assert nginx.count("location = /_auth") == 2
    assert nginx.count("auth_request /_auth;") == 4          # /hls/ and /webrtc/, :80 and :443
    assert nginx.count("proxy_pass http://app:8000/auth/video;") == 2
    assert nginx.count('proxy_set_header Accept "application/json";') == 2
    assert nginx.count("proxy_method GET;") == 2
    assert nginx.count("location = /cameras/state { return 403; }") == 2
    assert nginx.count("location = /cameras/update_stats { return 403; }") == 2


def test_media_ports_are_not_published_and_app_nginx_have_fixed_ips():
    compose = _read("docker-compose.yml")
    compose = compose.replace("${AERIS_HTTP_PORT:-8000}", "8000")   # optional host port, 8000 by default
    published = set(re.findall(r'^\s+- "(\d+):\d+(?:/udp)?"', compose, re.M))
    assert published == {"8000", "1935", "8189", "80", "443"}
    assert "ipv4_address: 172.31.77.10" in compose and "ipv4_address: 172.31.77.11" in compose
    assert "ip_range: 172.31.77.128/25" in compose
    assert "${DRONE" not in compose  # no required-variable interpolation: it would break `up` for every profile


def test_mediamtx_trusts_only_app_and_nginx_and_drones_can_only_publish():
    cfg = _read("deployment/mediamtx.yml").replace("\r\n", "\n")
    any_user = cfg.split("- user: any")[1].split("- user:")[0]
    assert "ips: []" not in any_user
    assert "172.31.77.0/24" not in any_user and "172.31.77.1'" not in any_user   # gateway never trusted
    assert "172.31.77.10" in any_user and "172.31.77.11" in any_user
    drone = cfg.split("- user: drone-placeholder")[1].split("\n\n")[0]
    assert "pass: sha256:" in drone and "- action: publish" in drone
    assert "action: read" not in drone and "action: api" not in drone
    assert "X-Worker-Token: $WORKER_TOKEN" in cfg                                # hooks keep their token


def test_drone_password_is_generated_and_never_committed():
    assert "MTX_AUTHINTERNALUSERS_1_PASS" in _read("scripts/init_env.py")
    env_example = _read(".env.example")
    assert not re.search(r"(?m)^MTX_AUTHINTERNALUSERS_1_PASS=", env_example)     # absent => nobody can publish


def test_empty_drone_password_cannot_open_publishing():
    compose = _read("docker-compose.yml")
    # MediaMTX treats an empty password as "no password": the entrypoint must clear the override then
    assert '[ -n "$$MTX_AUTHINTERNALUSERS_1_PASS" ] || unset MTX_AUTHINTERNALUSERS_1_USER MTX_AUTHINTERNALUSERS_1_PASS; exec /mediamtx "$$@"' in compose

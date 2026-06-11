from cloud_marketplace_copilot.services.machine_control import (
    detect_machine_request,
    resolve_vm,
)


def test_detect_start_vm():
    assert detect_machine_request("Ligar a VM web-prod") == ("start", "web-prod")


def test_detect_stop_vm():
    detected = detect_machine_request("Desligar maquina app-01")
    assert detected is not None
    assert detected[0] == "stop"


def test_detect_restart():
    assert detect_machine_request("Reiniciar instancia db-master") == ("restart", "db-master")


def test_detect_ssh():
    assert detect_machine_request("Quero acessar via ssh a vm web-prod") == ("ssh", "web-prod")


def test_detect_none_generic():
    assert detect_machine_request("Qual o saldo do cliente?") is None


def test_resolve_vm_by_name():
    vms = [
        {"id": 1, "name": "web-prod", "nome": "web-prod", "status": "running"},
        {"id": 2, "name": "db-master", "nome": "db-master", "status": "stopped"},
    ]

    class _FakeList:
        @staticmethod
        def list_cliente_vms(_cliente_id):
            return vms

    import cloud_marketplace_copilot.services.machine_control as mc

    original = mc.list_cliente_vms
    mc.list_cliente_vms = _FakeList.list_cliente_vms
    try:
        vm = resolve_vm(1, "web-prod", "ligar vm web-prod")
        assert vm is not None
        assert vm["name"] == "web-prod"
    finally:
        mc.list_cliente_vms = original

from aistack.contracts.linux_service_declaration import LinuxServiceDeclaration


def test_a_declaration_defaults_to_not_on_demand():
    declaration = LinuxServiceDeclaration(service="mariadb", host="192.168.1.40")

    assert declaration.service == "mariadb"
    assert declaration.host == "192.168.1.40"
    assert declaration.on_demand is False


def test_an_on_demand_declaration_is_accepted():
    declaration = LinuxServiceDeclaration(
        service="postgresql", host="192.168.1.41", on_demand=True
    )

    assert declaration.on_demand is True

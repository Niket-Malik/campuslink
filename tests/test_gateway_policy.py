"""Policy generation contract tests. These do NOT validate kernel behavior."""
import pytest
from gateway.controller import BindingUnavailable,Gateway,validate_config


def config():return dict(wan='enp0s3',lan='enp0s8',gateway='10.20.30.1',subnet='10.20.30.0/24')


def test_unsafe_config_rejected():
    c=config();c['wan']='x; reboot'
    with pytest.raises(ValueError):validate_config(c)
    c=config();c['lan']=c['wan']
    with pytest.raises(ValueError):validate_config(c)


def test_directions_counter_stability_and_cleanup(monkeypatch):
    import gateway.controller as module
    calls=[];rules=[]
    monkeypatch.setattr(module,'run',lambda *args,**kw:calls.append(args) or '')
    g=Gateway(config());g.nft=lambda text:rules.append(text)
    g.binding=lambda ip:'02:ca:00:00:00:01'
    client=dict(id=17,ip='10.20.30.100',mac='02:ca:00:00:00:01',download=5000,upload=1000)
    g.reconcile([client])
    classes=[x for x in calls if x[:3]==('tc','class','replace')]
    assert any('enp0s8' in x and '5000kbit' in x for x in classes)
    assert any('enp0s3' in x and '1000kbit' in x for x in classes)
    assert 'c17_up' in rules[-1] and 'c17_down' in rules[-1]
    calls.clear();g.reconcile([client]);assert 'add counter' not in rules[-1]
    assert not any(x[:2]==('tc','class') for x in calls)
    g.reconcile([])
    assert any(x[:3]==('tc','class','del') for x in calls)
    assert not g.tc_ids


def test_unknown_fields_and_unbounded_policy_rejected(monkeypatch):
    g=Gateway(config());g.binding=lambda ip:'02:ca:00:00:00:01'
    with pytest.raises(ValueError):g.validate_client(dict(id=1,ip='10.20.30.100',mac='a',download=0,upload=1000))
    with pytest.raises(ValueError):g.reconcile([dict(command='reboot')])


def test_forwarding_has_no_established_bypass(monkeypatch):
    import gateway.controller as module
    calls=[]
    monkeypatch.setattr(module,'run',lambda *args,**kw:calls.append(args) or '')
    g=Gateway(config());rules=[];g.nft=lambda s:rules.append(s);g.setup()
    assert 'ip saddr . ether saddr @authorized jump up' in rules[0]
    assert 'ip daddr @downloads ct state established,related jump down' in rules[0]
    assert 'ct state established,related accept' not in rules[0]
    assert 'meta nfproto ipv6 drop' in rules[0]
    assert 'chain captive_redirect { type nat hook prerouting' in rules[0]
    assert 'chain source_nat { type nat hook postrouting' in rules[0]
    assert rules[0].startswith('add table inet campus\ndelete table inet campus\n')
    assert all(args[-1] == 'fffe' for args in calls if args[:3] == ('tc','qdisc','replace'))
    assert calls[-1] == ('sysctl', '-w', 'net.ipv4.ip_forward=1')


def test_lost_binding_does_not_drop_other_clients(monkeypatch):
    monkeypatch.setattr('gateway.controller.run', lambda *args, **kw: '')
    gateway = Gateway(config())
    rules = []
    gateway.nft = rules.append
    mac = '02:ca:00:00:00:01'

    def binding(ip):
        if ip.endswith('.100'):
            raise BindingUnavailable('Lease expired')
        return mac

    gateway.binding = binding
    clients = [dict(id=index, ip=f'10.20.30.{99 + index}', mac=mac, download=1000, upload=1000)
               for index in (1, 2)]
    assert gateway.reconcile(clients) == [1]
    assert gateway.ids == {2}
    assert '10.20.30.101' in rules[-1] and '10.20.30.100' not in rules[-1]

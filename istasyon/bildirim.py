"""Windows bildirimi: programın kendi adı ve simgesiyle görünür, tıklanınca pencereyi açar."""
from .kisayol import KIMLIK

_son = []       # gösterilen bildirimler bellekten silinirse tıklama çalışmaz


def goster(baslik, metin, tiklaninca):
    from winrt.windows.data.xml.dom import XmlDocument
    from winrt.windows.ui.notifications import ToastNotification, ToastNotificationManager

    xml = XmlDocument()
    xml.load_xml('<toast><visual><binding template="ToastGeneric"><text/><text/></binding></visual><audio silent="true"/></toast>')
    yazi = xml.get_elements_by_tag_name("text")
    yazi.item(0).append_child(xml.create_text_node(baslik))
    yazi.item(1).append_child(xml.create_text_node(metin))
    b = ToastNotification(xml)
    b.add_activated(lambda *_: tiklaninca())
    ToastNotificationManager.create_toast_notifier_with_id(KIMLIK).show(b)
    _son[:] = _son[-9:] + [b]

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


def linux_goster(baslik, metin):
    """Linux bildirim sunucusu; ses ayrıca alarm ayarına göre çalınır."""
    import subprocess
    subprocess.run(["notify-send", "--app-name=OrbitShelter", "--hint=boolean:suppress-sound:true",
                    "--", baslik, metin], check=True, timeout=5, capture_output=True)


def linux_ses():
    """PortAudio üzerinden Windows'taki alarma benzer üç kısa ses."""
    import numpy as np
    import sounddevice as sd
    fs = 48000
    ton = (0.2 * np.sin(2 * np.pi * 880 * np.arange(fs // 5) / fs)).astype(np.float32)
    dalga = np.tile(np.concatenate((ton, np.zeros(int(fs * 0.06), dtype=np.float32))), 3)
    with sd.OutputStream(samplerate=fs, channels=1, dtype="float32") as akis:
        akis.write(dalga.reshape(-1, 1))

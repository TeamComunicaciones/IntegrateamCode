"""Pasos de eSIM en Poliedro/Traffic que se repiten entre módulos (hoy: PORTABILIDADES).

Las funciones reciben el `browser` de Selenium y no dependen del módulo que las usa.
La lógica es la misma que ya funciona en PRE-SIM (navegacion/preactivador.py).
"""
import re
import time
import unicodedata

from selenium.common.exceptions import NoAlertPresentException, UnexpectedAlertPresentException
from selenium.webdriver.common.keys import Keys


# CaptureData: checkbox eSIM (oculto con opacity 0) y el campo donde Poliedro deja el Iccid generado
ID_CHECK_ESIM = 'DetailProduct_CheckEsim'
ID_SPAN_CHECK_ESIM = 'chkesim'
ID_ICCID = 'DetailProduct_Iccid'

# Activation: banner que pregunta a qué correo enviar el QR de la eSIM
ID_CORREO_QR = 'textmailvalidate'
ID_ACEPTAR_QR = 'btnOkModal'
ID_ERROR_CORREO_QR = 'msjerrormail'

# Recuadro que sale en portas después del QR, antes del resultado con el MSISDN
TEXTO_RECORDATORIO_PORTA = 'realizada satisfactoriamente'


class AvisoPoliedro(Exception):
    """Poliedro respondió con un aviso (alert o error en el banner) al activar."""
    def __init__(self, aviso):
        super().__init__(aviso)
        self.aviso = aviso


def normalizar(texto):
    """Minúsculas y sin tildes, para comparar textos de la página."""
    texto = unicodedata.normalize('NFKD', str(texto or ''))
    return ''.join(c for c in texto if not unicodedata.combining(c)).strip().lower()


def primero(*valores):
    """Devuelve el primer valor no vacío (orden de prioridad), o ''."""
    for valor in valores:
        if valor is not None and str(valor).strip() and str(valor).strip().lower() != 'nan':
            return str(valor).strip()
    return ''


def leer_alerta(browser):
    """Texto del alert del navegador (y lo cierra), o None si no hay."""
    try:
        alerta = browser.switch_to.alert
        texto = alerta.text
        alerta.accept()
        return (texto or '').strip() or 'Aviso sin texto'
    except NoAlertPresentException:
        return None
    except UnexpectedAlertPresentException as e:
        return (getattr(e, 'alert_text', None) or str(e)).strip()
    except Exception:
        return None


def _check_esim_marcado(browser):
    try:
        if browser.find_element_by_id(ID_CHECK_ESIM).is_selected():
            return True
    except Exception:
        pass
    try:
        clases = browser.find_element_by_id(ID_SPAN_CHECK_ESIM).get_attribute('class') or ''
        return 'checkBoxChecked' in clases.split()
    except Exception:
        return False


def marcar_check_esim(browser):
    """Marca el checkbox eSIM de CaptureData. Lanza Exception si no queda marcado."""
    if _check_esim_marcado(browser):
        return
    check = browser.find_element_by_id(ID_CHECK_ESIM)
    try:
        check.click()
    except Exception:
        # Checkbox oculto por estilos: click por JS
        browser.execute_script("arguments[0].click();", check)
    time.sleep(1)
    if not _check_esim_marcado(browser):
        raise Exception('No se pudo marcar la casilla eSIM')


def valor_iccid(browser):
    try:
        return (browser.find_element_by_id(ID_ICCID).get_attribute('value') or '').strip()
    except Exception:
        return ''


def esperar_iccid(browser, timeout=30):
    """Iccid que Poliedro genera al marcar eSIM, o '' si no aparece en `timeout` segundos."""
    fin = time.time() + timeout
    while True:
        iccid = valor_iccid(browser)
        if iccid or time.time() >= fin:
            return iccid
        time.sleep(1)


def banner_qr_visible(browser):
    try:
        return browser.find_element_by_id(ID_CORREO_QR).is_displayed()
    except Exception:
        return False


def confirmar_correo_qr(browser, destino, escribir=print, timeout=30):
    """En el banner del QR deja `destino` como correo y pulsa Aceptar.

    Lanza AvisoPoliedro si Poliedro responde con un alert o con el error del banner.
    """
    fin = time.time() + timeout
    while time.time() < fin and not banner_qr_visible(browser):
        aviso = leer_alerta(browser)
        if aviso:
            raise AvisoPoliedro(aviso)
        time.sleep(1)
    if not banner_qr_visible(browser):
        raise Exception('No apareció el banner del correo del QR')

    campo = browser.find_element_by_id(ID_CORREO_QR)
    if normalizar(campo.get_attribute('value')) != normalizar(destino):
        campo.clear()
        campo.send_keys(destino)
    # Salir del campo y dar tiempo a que Poliedro tome el correo completo antes de Aceptar
    campo.send_keys(Keys.TAB)
    time.sleep(1.5)
    aviso = leer_alerta(browser)
    if aviso:
        raise AvisoPoliedro(aviso)

    escribir(f'QR de la eSIM se envía a {destino}')
    browser.find_element_by_id(ID_ACEPTAR_QR).click()
    time.sleep(1)

    # Poliedro también puede mostrar el error dentro del mismo banner
    aviso = leer_alerta(browser)
    if aviso:
        raise AvisoPoliedro(aviso)
    try:
        error = browser.find_element_by_id(ID_ERROR_CORREO_QR)
        texto_error = error.text.strip() if error.is_displayed() else ''
    except Exception:
        texto_error = ''
    if texto_error:
        raise AvisoPoliedro(texto_error)


def aceptar_recordatorio_porta(browser):
    """Da Aceptar al recuadro "Solicitud de portabilidad realizada satisfactoriamente". True si lo hizo."""
    for modal in browser.find_elements_by_css_selector('.mensajeModal'):
        try:
            if not modal.is_displayed():
                continue
            if TEXTO_RECORDATORIO_PORTA not in normalizar(modal.text):
                continue
            for boton in modal.find_elements_by_css_selector('.okBtn'):
                if boton.is_displayed():
                    boton.click()
                    time.sleep(1)
                    return True
        except Exception:
            continue
    return False


def leer_id_solicitud(browser):
    """ID de solicitud de la porta, o None.

    Sale en el recuadro "Solicitud de portabilidad realizada satisfactoriamente" (campo
    "ID de solicitud") y, en la pantalla final, en el script como isPortRequest = "...".
    """
    try:
        for fieldset in browser.find_elements_by_tag_name('fieldset'):
            try:
                titulo = fieldset.find_element_by_tag_name('b').get_attribute('textContent') or ''
            except Exception:
                continue
            if normalizar(titulo) == 'id de solicitud':
                numero = re.sub(r'\D', '', (fieldset.get_attribute('textContent') or '').replace(titulo, ''))
                if numero:
                    return numero
    except Exception:
        pass
    try:
        encontrado = re.search(r'isPortRequest\s*=\s*"(\d+)"', browser.page_source or '')
        if encontrado:
            return encontrado.group(1)
    except Exception:
        pass
    return None


def leer_msisdn(browser):
    """MSISDN del resultado de la activación ("...el MSISDN asignado es <strong>3217464335</strong>"), o None."""
    for parrafo in browser.find_elements_by_css_selector('p.messageFormItem'):
        try:
            texto = parrafo.text or ''
            if 'MSISDN' not in texto:
                continue
            for fuerte in parrafo.find_elements_by_tag_name('strong'):
                numero = re.sub(r'\D', '', fuerte.text or '')
                if len(numero) >= 10:
                    return numero
            encontrado = re.search(r'MSISDN.*?(\d{10,})', texto)
            if encontrado:
                return encontrado.group(1)
        except Exception:
            continue
    return None

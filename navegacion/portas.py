from navegacion import sub_menu as sm, ventana_informacion 
from funcionalidad import  web_controller, poliedro, excel, clickImage
from recursos import botones, label, checkbox, colors, spinbox
import threading
from subprocess import Popen
import pyperclip
from datetime import datetime, timedelta
import time
import tkinter as tk
import customtkinter as ctk
import requests
from funcionalidad import poliedro_login_service
from funcionalidad import perfiles_credenciales as perfiles
from navegacion import modal_credenciales
import random
import os
import shutil
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select
from config.urls import traffic_url, poliedro_url
from funcionalidad import esim_poliedro
from openpyxl import load_workbook
from copy import copy


# Modo eSIM: columna del correo al que se envía el QR (si está vacía se usa CORREO)
COLUMNA_CORREO_QR = 'CORREO QR'
# ID de solicitud de la porta (recuadro "Resumen de portabilidad"); la columna se crea sola al guardar
COLUMNA_ID_SOLICITUD = 'ID SOLICITUD'
# CaptureData: datos del cliente
XPATH_TIPO_DOC = '/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div[2]/div[1]/div[2]/div[1]/div/span/span[1]/span/span[1]'
XPATH_CC_CLIENTE = '/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div[2]/div[1]/div[2]/div[2]/div/input'
XPATH_APELLIDO = '/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div[2]/div[1]/div[2]/div[3]/div/input'
# Activation: botón Activar (mismo que usa el flujo normal)
XPATH_BOTON_ACTIVAR = '/html/body/div/div[2]/section/div/div[2]/div[2]/main/div/strong/strong/div/input[2]'
TIMEOUT_MSISDN_ESIM = 180

# Elemento que confirma que Poliedro avanzó a cada página del flujo
XPATH_PAGINA_CAPTURA = '//*[@id="DetailProduct_Iccid"]'
XPATH_PAGINA_DEMOGRAPHIC = '//*[@id="PersonalInfo_Name"]'
XPATH_PAGINA_PRODUCTSERVICE = '/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div/div[1]/div/div[2]/div/div[1]/div[2]/div/span/span[1]/span/span[1]'
TIMEOUT_PASO = 30
# Donde Poliedro muestra avisos de error en las páginas de Traffic
SELECTORES_AVISOS = ('.errorFormItem', '.field-validation-error', '.validation-summary-errors li',
                     '#msjerrormail', '.mensajeModal .estiloTexto')


class ErrorPaso(Exception):
    """Poliedro no dejó avanzar en un paso antes de Activar: la porta no se envió."""
    def __init__(self, paso, detalle):
        super().__init__(f'{paso}: {detalle}')
        self.paso = paso
        self.detalle = detalle


class SessionExpiredError(Exception):
    """Se lanza cuando detectamos que Poliedro devolvió al login (sesión expirada)."""
    pass

class Portas:
 
    def __init__(self, master, on_of, alertas):
        self.pagina = ''
        self.alertas = alertas
        self.on_of = on_of
        self.errorCorreo=False
        self.master = master
        self.poliedro = poliedro.Poliedro()
        self.excel = excel.Excel_controller()
        _carpeta = os.path.join(os.path.expanduser("~"), "Documents", "TeamComunicaciones", "portas")
        os.makedirs(_carpeta, exist_ok=True)
        self.excel_path = os.path.join(_carpeta, "portabilidad.xlsx")
        if not os.path.exists(self.excel_path):
            shutil.copy2(r'src\portas\portabilidad.xlsx', self.excel_path)
        self.link= poliedro_url()
        self.link2=poliedro_url('activaciones/http/REINGENIERIA/pagDispatcherEntradaModernizacion.asp?Site=1')
        self.link_google_messages = 'https://messages.google.com/web/conversations'
        self.link_mysms = 'https://app.mysms.com/#87472'

        self.label = label.Label().create_label(master, 'PORTABILIDADES', 0.2, 0.0, 0.5,0.2, letterSize= 25)
        self.ventana_informacion =  ventana_informacion.Ventana_informacion(master)
        self.submenu= sm.Sub_menu(master, 4, boton1=['ABRIR LISTA', self.abrir_excel], boton2=['ABRIR PAGINA', self.abrir_pagina], boton3=['CREDENCIALES', lambda: modal_credenciales.abrir_modal(master.winfo_toplevel())], boton4=['START', self.ejecuccionHilo])
        self.time = tk.StringVar()
        self.time.set('1.5')
        self.master = master
        boton = botones.Buttons()
        self.cookie_header = {}
        color = colors.Colors()
        self.checkbox = checkbox.Checkbox()
        self.checkbox2 = checkbox.Checkbox()
        self.checkbox_var = tk.BooleanVar()
        self.tropas = tk.BooleanVar()
        self.validacionImgs = tk.BooleanVar()
        # self.checkbox_validacionImgs =  checkbox.Checkbox().create_checkbox(self.submenu.submenu, 'Configurar Imagenes.', self.on_checkbox_change_configuracion, self.validacionImgs)
        self.checkbox_festivo = checkbox.Checkbox().create_checkbox(self.submenu.submenu, 'Lunes Festivo.', self.on_checkbox_change, self.checkbox_var)
        self.checkbox_tropas =  checkbox.Checkbox().create_checkbox(self.submenu.submenu, 'Tropas.', self.on_checkbox_change_tropas, self.tropas)
        # Modo eSIM: se toma al pulsar START (self.es_esim)
        self.esim = tk.BooleanVar()
        self.es_esim = False
        self.checkbox_esim = checkbox.Checkbox().create_checkbox(self.submenu.submenu, 'eSIM.', self.on_checkbox_change_esim, self.esim)
        self.repeticiones = '1'
        self.repeticionesEdit = tk.StringVar()
        self.repeticionesEdit.set(self.repeticiones)
        self.titulo = label.Label().create_label(self.submenu.submenu, 'Ciclos', 0.10, 0.59, 0.33, 0.05, letterSize=16)
        self.titulo.configure(anchor='w')
        input_widget3 = ctk.CTkEntry(self.submenu.submenu, textvariable=self.repeticionesEdit)
        input_widget3.place(relx=0.45, rely=0.59, relheight=0.05, relwidth=0.20)
        self.okBotton3 = boton.create_button(self.submenu.submenu, 'OK', 0.66, 0.59, 0.15, 0.05, self.cambioCiclos)
        self.okBotton3.configure(fg_color= color.team, text_color= 'white')

        # Configuracion para tiempo de espera
        self.tiempo_espera_label = label.Label().create_label(self.submenu.submenu, 'Tiempo de espera', 0.10, 0.46, 0.6, 0.04, letterSize=16)
        self.tiempo_espera_label.configure(anchor='w')

        self.spinbox_tiempo_espera = spinbox.CTkSpinbox(self.submenu.submenu, from_=5, to=60, default=5)
        self.spinbox_tiempo_espera.place(relx=0.10, rely=0.50, relheight=0.06, relwidth=0.55)

        # Si el usuario no presiona OK, toma el valor por defecto
        self.valor = self.spinbox_tiempo_espera.get_value()

        self.tiempo_espera_okbutton = boton.create_button(self.submenu.submenu, 'OK', 0.66, 0.50, 0.15, 0.05, self.guardar_tiempo_espera)
        self.tiempo_espera_okbutton.configure(fg_color=color.team, text_color='white')

        # Las credenciales se editan con el botón CREDENCIALES del submenú
        # (ventana compartida por los módulos de Poliedro: navegacion/modal_credenciales.py).
        self.perfil = None  # copia del perfil activo, tomada al pulsar START

        self.checkbox_modo_captura_datos = checkbox.Checkbox()
        self.modo_captura_datos = tk.BooleanVar()
        self.checkbox_modo_captura_datos = checkbox.Checkbox().create_checkbox(self.submenu.submenu, 'Envio de datos por API', self.on_checkbox_change_modo_captura, self.modo_captura_datos)

    def guardar_tiempo_espera(self):
        self.valor = self.spinbox_tiempo_espera.get_value()
        self.ventana_informacion.write(f'Tiempo de espera configurado: {self.valor} segundos')

    def on_checkbox_change_modo_captura(self):
        if self.modo_captura_datos.get():
            self.ventana_informacion.write('Envio de datos por API (No visible en navegador)')
        else:
            self.ventana_informacion.write('Envio de datos por Web (Visible en navegador)') 
        
    def on_checkbox_change(self):
        if self.checkbox_var.get():
            self.ventana_informacion.write('Lunes Festivo activado, se reagendara a martes de ser necesario')
        else:
            self.ventana_informacion.write('Lunes Festivo desactivado')

    def on_checkbox_change_tropas(self):
        if self.tropas.get():
            self.ventana_informacion.write('Cambiando modalidad a Tropas')
        else:
            self.ventana_informacion.write('Cambiando modalidad a Estandar')
        self.poliedro.manejoTropas(self.tropas.get())

    def on_checkbox_change_esim(self):
        if self.esim.get():
            self.ventana_informacion.write(f'Modo eSIM activado: SERIAL puede ir vacío, el QR se envía a {COLUMNA_CORREO_QR} (o CORREO)')
        else:
            self.ventana_informacion.write('Modo eSIM desactivado')

    def cambioCiclos(self):
        self.repeticiones = self.repeticionesEdit.get()
        self.ventana_informacion.write(f'Numero de repeticiones configurado en {self.repeticiones}')

    
    def abrir_excel(self):
        self.ventana_informacion.write('excel portabilidad abierto recuerde cerrar antes de iniciar')
        os.startfile(self.excel_path)
        stdout, stderr = p.communicate()

    def cambioIntervalo(self):
        min = 1.5
        if float(self.time.get()) < min:
            self.time.set(str(min))
            self.ventana_informacion.write(f'intervalo no puede ser menor a {min} segundos')
        self.portas.actualizarIntervalo(self.time.get())
        self.ventana_informacion.write(f'intervalo {self.time.get()} segundos')
    
    def abrir_pagina(self):
        perfil = modal_credenciales.credenciales_listas(self.submenu.submenu, self.ventana_informacion)
        if perfil is None:
            return

        self.ventana_informacion.write('Navegador abierto')
        class Abrir_pagina1(web_controller.Web_Controller):pass
        self.portas = Abrir_pagina1(float(self.time.get()))
        self.portas.openEdge()
        self.portas.selectPage(self.link)
        self.titulo = label.Label().create_label(self.submenu.submenu, 'Intervalos', 0.10, 0.66, 0.33, 0.05, letterSize=16)
        self.titulo.configure(anchor='w')
        input_widget = ctk.CTkEntry(self.submenu.submenu, textvariable=self.time)
        input_widget.place(relx=0.45, rely=0.66, relheight=0.05, relwidth=0.20)
        boton = botones.Buttons()
        color = colors.Colors()
        self.okBotton = boton.create_button(self.submenu.submenu, 'OK', 0.66, 0.66, 0.15, 0.05, self.cambioIntervalo)
        self.okBotton.configure(fg_color= color.team, text_color= 'white')

        time.sleep(2)
        if perfil['metodo_otp'] == perfiles.METODO_MYSMS:
            self.portas.script(f"window.open('{self.link_mysms}', '_blank');")
        elif perfil['metodo_otp'] == perfiles.METODO_GOOGLE:
            self.portas.script(f"window.open('{self.link_google_messages}', '_blank');")

    def ejecuccionHilo(self):
        perfil = modal_credenciales.credenciales_listas(self.submenu.submenu, self.ventana_informacion)
        if perfil is None:
            return
        self.perfil = perfil
        self.es_esim = self.esim.get()
        if self.es_esim:
            self.ventana_informacion.write('Modo eSIM')
            self._agregar_columna_correo_qr()
        hilo_portas = threading.Thread(target=self.ejecuccion)
        hilo_portas.start()
    
    def ejecuccion(self):
        try:
            self.on_of(False)
            self.ventana_informacion.write('Empezando ejecuccion')

            self.poliedro.definirBrowser(self.portas)
            
            # Inicializar el servicio de login
            self.poliedro_login_service = None
            if not self.login():
                self.ventana_informacion.write('❌ Error en login, verifique sus credenciales')
                self.on_of(True)
            time.sleep(2)

            if not self.tropas.get():
                try:
                    self.portas.click('/html/body/div/div[2]/section/div/div[1]/aside/nav/div[2]/ul/li[last()]/a')
                except:
                    pass

            # self.portas.click('/html/body/div/div[2]/section/div/div[1]/aside/nav/div[2]/ul/li[13]/a')
            self.poliedro.seleccionAcceso('290')
            if not self.wait_for_loading():
                raise Exception("Timeout esperando que la página cargue")
            self.excel.leer_excel(self.excel_path, 'CC CLIENTE', dtype={'SERIAL': str, 'SERIAL2': str})
            if not self.es_esim:
                # En eSIM SERIAL viene vacío: esto lo convertiría en el texto "nan"
                self.excel.quitarFormatoCientifico('SERIAL')

            for i in range(int(self.repeticiones)):
                self.ciclo = True
                self.contador = 0
                self.iteraciones()

            self.ventana_informacion.write('Proceso terminado')
            self.on_of(True)
            
        except Exception as e:
            if "Error crítico: Fallo en login de Poliedro" in str(e):
                self.ventana_informacion.write(f'se detiene el programa error en login: {e}')
                self.alertas('se detiene el programa error en login')
            else: 
                self.ventana_informacion.write(f'se detiene el programa error: {e}')
                self.alertas('se detiene el programa error')
            
            raise Exception('se detiene el programa')

    def iteraciones(self):

        while self.ciclo:
            if self.contador == self.excel.cantidad:
                self.ciclo = False
            else:
                try:
                    self.ventana_informacion.write(f'Portando numero {self.contador+1} de {self.excel.cantidad}')
                    self.crearVariablesExcel(self.contador)
                    if str(self.msisdn) != 'nan':
                        self.ventana_informacion.write(f'Portabilidad ya realizada o con error ya detectado')
                        self.contador += 1
                        continue
                    else:
                        self.start_time = time.time()
                        self.paso = 'CaptureData'
                        self.activar_pulsado = False
                        self.id_solicitud = None
                        # Si la sesión expira a mitad del flujo, re-login y reintenta sin marcar error.
                        self._run_with_relogin(
                            self.rellenoPrimerFormulario,
                            max_retries=2,
                            context=f"registro {self.contador+1}",
                        )
                except PermissionError:
                    # Excel abierto: seguir solo gastaría eSIMs sin poder guardar el resultado
                    raise
                except Exception as e:
                    self._registrar_fallo(e)
                
                # PAUSA ALEATORIA ENTRE TRANSACCIONES PARA EVITAR DETECCIÓN DE BOT
                base = self.valor
                variacion = random.randint(1,3)
                tiempo_pausa = random.randint(base - variacion, base + variacion)
                self.ventana_informacion.write(f"⏳ Pausa anti-bot: {tiempo_pausa}s entre transacciones...")
                time.sleep(tiempo_pausa)

    def crearVariablesExcel(self,i):
        self.idCliente = str(self.excel.excel['CC CLIENTE'][i])
        self.fechaExpedicion = str(self.excel.excel['FECHA EXPEDICION'][i])
        self.apellido = str(self.excel.excel['APELLIDO CLIENTE'][i])
        self.nombre = str(self.excel.excel['NOMBRE CLIENTE'][i])
        self.idVendedor = str(self.excel.excel['CEDULA VENDEDOR'][i])
        self.min = str(self.excel.excel['NUMERO MOVIL'][i])
        # En eSIM el Iccid lo genera Poliedro al marcar la casilla
        self.iccid = '' if self.es_esim else excel.limpiar_decimal(self.excel.excel['SERIAL'][i])[-12:]
        self.correo_qr = self._celda(COLUMNA_CORREO_QR, i)
        self.iccid2 = excel.limpiar_decimal(self.excel.excel['SERIAL2'][i])[-12:]
        self.nip = str(self.excel.excel['NIP'][i])
        tamañoNip = len(self.nip)
        while (tamañoNip<5):
            self.nip = '0' + str(self.nip)
            tamañoNip += 1
        self.nombre = str(self.excel.excel['NOMBRE CLIENTE'][i])
        self.correo = str(self.excel.excel['CORREO'][i])
        self.tipoLinea = str(self.excel.excel['TIPO DE LINEA'][i])
        self.tipo = 'cedula'
        self.msisdn = str(self.excel.excel['MSISDN'][i])

    def rellenoPrimerFormulario(self):
        if getattr(self, 'activar_pulsado', False):
            # _run_with_relogin reintenta la fila si la sesión expiró: después de Activar no se repite
            raise Exception('La sesión expiró después de dar Activar')
        self.pagina = 1
        self.paso = 'CaptureData'
        if not self.wait_for_loading():
            raise Exception("Timeout esperando carga inicial en captura_datos")
        if len(self.idCliente) == 9:
            self.captarError('','No se admite cedula de 9 digitos')
        else:
            if self.es_esim:
                # Orden de la página en eSIM: datos del cliente, casilla eSIM, vendedor, móvil, NIP y fecha
                self.poliedro.tipoDoc(self.tipo, XPATH_TIPO_DOC)
                self.poliedro.rellenoFormulario(2, [[XPATH_CC_CLIENTE, self.idCliente], [XPATH_APELLIDO, self.apellido]])
                if not self.generar_iccid_esim():
                    return
            else:
                self.portas.eraseLetter('//*[@id="DetailProduct_Iccid"]', 20)
                self.portas.insert('//*[@id="DetailProduct_Iccid"]', self.iccid, enter=True)
            if str(self.iccid2) != 'nan':
                try:
                    self.portas.insert('//*[@id="DetailProduct_MinBroughtPortability"]', self.iccid2)
                    minpre = False
                except: minpre = False
            else:
                try:
                    self.portas.waitExist('//*[@id="DetailProduct_MinBroughtPortability"]', write=True)
                    minpre = True
                except: minpre = False
            if minpre: 
                self.captarError('','Se necesita Min preactivado')
                # raise('Se necesita Min preactivado')
            else:
                primerFormulario = [
                    ['//*[@id="DetailProduct_SellerId"]', self.idVendedor],
                    ['/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div[2]/div[3]/div/div[1]/div[2]/input', self.min],
                    ['/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div[2]/div[3]/div/div[1]/div[3]/div/input', self.nip],
                ]
                if not self.es_esim:
                    # En eSIM los datos del cliente ya se llenaron antes de la casilla
                    self.poliedro.tipoDoc(self.tipo, XPATH_TIPO_DOC)
                    primerFormulario = [[XPATH_CC_CLIENTE, self.idCliente], [XPATH_APELLIDO, self.apellido]] + primerFormulario
                print('listos formularios')
                self.poliedro.rellenoFormulario(len(primerFormulario), primerFormulario)
                fecha = self.portas.value('/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div[2]/div[3]/div/div[1]/div[4]/div/input')
                fecha = datetime.strptime(fecha, '%d/%m/%Y')
                if 5 <= fecha.weekday() <= 7:
                    print("La fecha cae entre sabado y domingo.")
                    if self.checkbox_var.get():
                        festivo = 1
                    else:
                        festivo = 0
                    dias_hasta_lunes = (0 + festivo - fecha.weekday()) % 7
                    proximo_lunes = fecha + timedelta(days=dias_hasta_lunes)
                    newfecha = proximo_lunes.strftime('%d/%m/%Y')
                    print(newfecha)
                    self.portas.eraseLetter('/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div[2]/div[3]/div/div[1]/div[4]/div/input', 10)
                    self.portas.insert('/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div[2]/div[3]/div/div[1]/div[4]/div/input', newfecha)
                if self.checkbox_var.get() and fecha.weekday() ==0:
                    print("La fecha cae lunes festivo")
                    if self.checkbox_var.get():
                        festivo = 1
                    else:
                        festivo = 0
                    dias_hasta_lunes = (0 + festivo - fecha.weekday()) % 7
                    proximo_lunes = fecha + timedelta(days=dias_hasta_lunes)
                    newfecha = proximo_lunes.strftime('%d/%m/%Y')
                    print(newfecha)
                    self.portas.eraseLetter('/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div[2]/div[3]/div/div[1]/div[4]/div/input', 10)
                    self.portas.insert('/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div[2]/div[3]/div/div[1]/div[4]/div/input', newfecha)

                else:
                    print("La fecha no cae entre sabado y domingo.")
                if str(self.fechaExpedicion) != 'nan':
                    try:
                        self.portas.insert('/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div[2]/div[1]/div[3]/div[1]/div/input', self.fechaExpedicion)
                    except:
                        pass
                # Check de tratamiento de datos
                #self.portas.click('DetailProduct_PortaTrataDatosCheck', 'id')
                time.sleep(0.5)
                # Check de número de portabilidad
                self.portas.click('//*[@id="div_PortabilityNumber"]/div[1]/input', 'xpath')
                time.sleep(2)
                self.portas.click('/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div[2]/div[5]/input[1]')
                if not self.wait_for_loading():
                    raise Exception("Timeout esperando carga inicial en captura_datos")
                try: self.portas.click('/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div[2]/div[5]/input[1]')
                except: pass
                self.pagina = 2
                options = [
                    ['/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div/div[6]/div/span'],
                    ['/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div[2]/div[4]/ul/li'],
                    ['/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div/div[4]/div[2]/div[1]/div/div/div'],
                    ['/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div/div[3]/div[2]/div[1]/div/div[2]/div[2]/div'],
                ]
                functionList = [
                    self.validado,
                    self.errorDuplaIccid,
                    self.errorKitRegistrado,
                    self.lecturaIccidResponse,
                ]
                self.poliedro.detectOption(options, functionList, NoneFunc=self.errorGeneral)
    
    def lecturaIccidResponse(self):
        self.captarError('/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div/div[3]/div[2]/div[1]/div/div[2]/div[2]/div')
    
    def errorDuplaIccid(self):
        self.captarError('/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div[2]/div[4]/ul/li')
    
    def errorKitRegistrado(self):
        mensaje = self.portas.read('/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div/div[4]/div[2]/div[2]/div/div/div')
        if 'linea no se' in mensaje:
            self.captarError('/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div/div[4]/div[2]/div[1]/div/div/div')
        elif mensaje == '':
            self.captarError('/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div/div[3]/div[2]/div[5]/div/div[2]/div[1]/div')
        else:
            self.captarError('/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div/div[4]/div[2]/div[2]/div/div/div')
    
    def validado(self):
            
            self.paso = 'Validation'
            self.portas.selectPage(traffic_url("/Validation"))
            if not self.wait_for_loading():
                raise Exception("Timeout esperando carga de Validation")
            try:
                self.portas.click('btnNext', 'id')
            except Exception:
                # Sin botón Siguiente: Poliedro muestra el motivo (p. ej. 'Porta ya registrada')
                try:
                    mensaje = self.portas.read('/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div/div[4]/div[2]/div[1]/div/div/div')
                except Exception:
                    mensaje = ''
                raise ErrorPaso('Validation', mensaje or self._avisos_en_pagina() or 'no se pudo dar Siguiente')
            if not self.wait_for_loading():
                raise Exception("Timeout esperando carga después de Validation")
            self._esperar_pagina(XPATH_PAGINA_DEMOGRAPHIC)

            self.paso = 'Demographic'
            if self.modo_captura_datos.get():
                self.validado_api()
            else:
                self.validado_web()
            self._esperar_pagina(XPATH_PAGINA_PRODUCTSERVICE)

            self.paso = 'ProductService'
            self.pagina = 4
            self.poliedro.tipoDoc('al', XPATH_PAGINA_PRODUCTSERVICE)
            self.poliedro.tipoDoc('w', '/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div/div[1]/div/div[2]/div/div[1]/div[3]/div/span/span[1]/span/span[1]')
            self.portas.click('/html/body/div/div[2]/section/div/div[2]/div[2]/main/form/div/div[3]/input[2]')
            if not self.wait_for_loading():
                raise Exception("Timeout esperando carga después de ProductService")
            self._esperar_pagina(XPATH_BOTON_ACTIVAR)

            self.paso = 'Activation'
            self.pagina = 5
            if self.es_esim:
                self.activar_esim_porta()
                return
            # Desde aquí la porta pudo enviarse: un fallo ya no deja la fila para reintentar
            self.activar_pulsado = True
            self.portas.click(XPATH_BOTON_ACTIVAR)
            if not self.wait_for_loading():
                raise Exception("Timeout esperando carga inicial en captura_datos")
            optionsFinal = [
                ['/html/body/div/div[2]/section/div/div[2]/div[2]/main/div/div/div/strong/strong/div/div/div/p/text()[2]'],
                ['/html/body/div/strong/strong/div[3]/div[1]/div/button[2]'],
            ]
            functionListFinal = [
                self.errorTamañoDireccion,
                self.terminarPorta,
            ]
            self.poliedro.detectOption(optionsFinal, functionListFinal, NoneFunc=self.errorGeneral)
    
    def validado_web(self):
        """Versión Web de la captura de datos (visible en UI)"""
        #Saludo
        self.poliedro.tipoDoc('Sr', '//*[@id="select2-PersonalInfo_GreetingId-container"]')
 
        #Nombre
        nombre_actual = self.portas.value("PersonalInfo_Name",'id')
        if not nombre_actual.strip():    
            self.portas.write("PersonalInfo_Name", self.nombre, 'id')
        
        #Apellido
        apellido_actual = self.portas.value("PersonalInfo_LastName",'id')
        if not apellido_actual.strip():
            self.portas.write("PersonalInfo_LastName", self.apellido, 'id')

        correo_actual = self.portas.value("PersonalInfo_Email","id")
        if not correo_actual or not correo_actual.strip():
            self.portas.write("PersonalInfo_Email", self.correo, 'id')

        #Telefono
        telefono_actual = self.portas.value("PhoneId","id")
        if not telefono_actual or not telefono_actual.strip():
            
            #Tipo
            self.selectDropDownNormal("PhoneClass","fijo")

            time.sleep(2)
            if not self.wait_for_loading():
                    raise Exception("Timeout esperando carga después de validación")

            #Indicativo
            self.selectDropDownNormal("Prefix","7")

            #Numero
            self.portas.write("PhoneNumber","8883136","id")
        
        #Tipo documento
        self.poliedro.tipoDoc('Cedula', '//*[@id="select2-PersonalInfo_DocumentTypeId-container"]')
 
        #Cedula
        id_actual = self.portas.value("PersonalInfo_Document",'id')
        if not id_actual.strip() or id_actual.strip() == "0":
            campo = self.portas.browser.find_element_by_id("PersonalInfo_Document")
            campo.clear()
            self.portas.write("PersonalInfo_Document", self.idCliente, 'id')

        #Dirección
        direccion_actual = self.portas.value("AddressId","id")
        if not direccion_actual or not direccion_actual.strip():
            self.selectDropDownNormal("AddressClassId","Otras")
            time.sleep(2)
            if not self.wait_for_loading():
                    raise Exception("Timeout esperando carga después de validación")
            
            self.portas.write("Address", "central", "id")
            self.selectDropDownNormal("Department","ANTIOQUIA")
            time.sleep(1)
            self.selectDropDownNormal("City","MEDELLIN")
            self.portas.write("Town", "Central", "id")

        #Pospago o prepago
        checkboxes = self.portas.browser.find_elements_by_xpath('//*[@id="PersonalInfo_ProductDonorOperator"]')
        if self.tipoLinea.lower() == "pospago":
            checkboxes[0].click()
        elif self.tipoLinea.lower() == "prepago":
            checkboxes[1].click()
        
        time.sleep(2)
        if not self.wait_for_loading():
                raise Exception("Timeout esperando carga después de validación")

        self.portas.click("btnNext", "id")

        if not self.wait_for_loading():
            raise Exception("Timeout esperando carga después de hacer clic en Siguiente")

    
    def validado_api(self):
        demographic_url = traffic_url("/Demographic/Index1")
        demographic_data = {               
            "PersonalInfo.GreetingId": "M",
            "PersonalInfo.Name": self.nombre,
            "PersonalInfo.LastName": self.apellido,
            "PersonalInfo.Email": "master.33@gmail.com",
            "PersonalInfo.Phone.PhoneId": "526553",
            "PersonalInfo.Phone.PhoneClass": "",
            "PersonalInfo.Phone.Prefix": "7",
            "PersonalInfo.Phone.PhoneNumber": "8883136",
            "PersonalInfo.EmailInitial": "master.33@gmail.com",
            "PersonalInfo.DocumentTypeId": "1",
            "PersonalInfo.Document": self.idCliente,
            "PersonalInfo.Address.AddressId": "",
            "PersonalInfo.Address.AddressClassId": "Otras",
            "PersonalInfo.Address.Address": "central",
            "PersonalInfo.Address.Department": "ANTIOQUIA",
            "PersonalInfo.Address.City": "MEDELLIN",
            "PersonalInfo.Address.Town": "Central",
            "PersonalInfo.ProductDonorOperator": self.tipoLinea
        }

        self.cookie_header['Cookie'] = self.portas.getCookies()
        cookies = self.portas.browser.get_cookies()
        session = requests.Session()
        for cookie in cookies:
            session.cookies.set(cookie['name'], cookie['value'])
            
        headers = {'Cookie': self.cookie_header['Cookie']}

        demographic_response = session.post(demographic_url, data=demographic_data, headers = headers)

        if demographic_response.status_code != 200:
            raise ErrorPaso('Demographic', f'Error en la URL de Demographic/Index1 (HTTP {demographic_response.status_code})')
        
        self.portas.selectPage(traffic_url("/ProductService"))
        if not self.wait_for_loading():
            raise Exception("Timeout esperando carga inicial en captura_datos")
        
    def selectDropDown(self, id, value):
        """
        Selecciona un valor de un dropdown usando el ID del elemento y el valor a seleccionar.
        """
        self.portas.click(f'select2-{id}-container', 'id')
        self.portas.write(f'/html/body/span/span/span[1]/input', value, 'xpath')
        self.portas.write(f'/html/body/span/span/span[1]/input', Keys.ENTER, 'xpath')
        
    def selectDropDownNormal(self, id, value):
        """
        Selecciona un valor de un <select> HTML clásico usando el ID del elemento y el texto visible.
        Coincidencia exacta, insensible a mayúsculas/minúsculas y tildes.
        """
        try:
            select_element = self.portas.browser.find_element_by_id(id)
            select = Select(select_element)

            value_normalized = str(value).strip().lower()
            matched = False

            # Buscar coincidencia exacta por texto visible (sin mayúsculas)
            for option in select.options:
                if option.text.strip().lower() == value_normalized:
                    option.click()
                    matched = True
                    break

            # Si no hay coincidencia por texto, intentar por value
            if not matched:
                select.select_by_value(value)

        except Exception as e:
            print(f"❌ Error en selectDropDownNormal({id}): {e}")
        

    def tryInsert(self, path, text):
        try: self.portas.insert(path, text) 
        except: pass
    
    def errorGeneral(self):
        aviso = esim_poliedro.leer_alerta(self.portas.browser) or self._avisos_en_pagina()
        raise ErrorPaso(getattr(self, 'paso', ''), aviso or 'no avanzó (sin aviso de Poliedro)')
    
    def terminarPorta(self):
        self.pagina = 6
        time.sleep(4)
        if not self.wait_for_loading():
            raise Exception("Timeout esperando carga inicial en captura_datos")
        # El ID de solicitud está en el recuadro de portabilidad: se lee antes de darle Aceptar
        self.id_solicitud = esim_poliedro.leer_id_solicitud(self.portas.browser)
        self.portas.click('/html/body/div/strong/strong/div[3]/div[1]/div/button[2]')
        time.sleep(1)
        if not self.wait_for_loading():
            raise Exception("Timeout esperando carga inicial en captura_datos")
        self.msisdn = self.portas.read('/html/body/div/div[2]/section/div/div[2]/div[2]/main/div/div/div/div/fieldset[3]/div/div/strong')
        print(self.msisdn)
        self.excel.guardar(self.contador,'MSISDN',self.msisdn, destino=self.excel_path)
        self._guardar_id_solicitud()
        elapsed_time = time.time() - self.start_time
        self.excel.guardar(self.contador,'MENSAJE',str(round(elapsed_time,2)), destino=self.excel_path)
        self._volver_a_captura()
        self.contador += 1

    def errorTamañoDireccion(self):
        self.captarError('/html/body/div/div[2]/section/div/div[2]/div[2]/main/div/div/div/strong/strong/div/div/div/p/text()[2]')
    
    # ---------------------------------------------------------------------
    # Modo eSIM
    # ---------------------------------------------------------------------

    def generar_iccid_esim(self):
        """Marca la casilla eSIM y guarda en SERIAL el Iccid que genera Poliedro.

        Devuelve False si no se pudo; la fila queda sin MSISDN para reintentarla en otra corrida.
        """
        browser = self.portas.browser
        try:
            esim_poliedro.marcar_check_esim(browser)
        except Exception as e:
            self._dejar_pendiente(str(e))
            return False
        if not self.wait_for_loading():
            raise Exception("Timeout esperando carga después de marcar eSIM")
        self.iccid = esim_poliedro.esperar_iccid(browser, timeout=30)
        if not self.iccid:
            self._dejar_pendiente('Poliedro no generó el ICCID de la eSIM')
            return False
        self.ventana_informacion.write(f'ICCID eSIM generado: {self.iccid}')
        try:
            self.excel.guardar(self.contador, 'SERIAL', self.iccid, destino=self.excel_path)
        except PermissionError:
            # Portar sin poder guardar el MSISDN dejaría la fila para repetirse
            self.ventana_informacion.write('❌ No se puede guardar en el Excel porque está abierto. Ciérrelo y pulse START de nuevo.')
            raise
        return True

    def activar_esim_porta(self):
        """Activar → correo del QR → recuadro de portabilidad → MSISDN.

        Si Poliedro responde "Buzón no válido" se reintenta: primero con el mismo
        correo (el rechazo a veces es pasajero) y luego con el siguiente: CORREO QR, CORREO.
        """
        browser = self.portas.browser
        correos = []
        for correo in (self.correo_qr, self.correo):
            correo = esim_poliedro.primero(correo)
            if correo and esim_poliedro.normalizar(correo) not in [esim_poliedro.normalizar(c) for c in correos]:
                correos.append(correo)
        if not correos:
            self.captarError('', f'No hay correo para enviar el QR ({COLUMNA_CORREO_QR} / CORREO)')
            return

        rechazados = []
        for correo in [correos[0]] + correos:
            try:
                if not esim_poliedro.banner_qr_visible(browser):
                    # Desde aquí la porta pudo enviarse: un fallo no previsto ya no deja la fila para reintentar
                    self.activar_pulsado = True
                    self.portas.click(XPATH_BOTON_ACTIVAR)
                esim_poliedro.confirmar_correo_qr(browser, correo, self.ventana_informacion.write)
                msisdn = self._esperar_msisdn_esim()
            except esim_poliedro.AvisoPoliedro as e:
                if 'buzon' not in esim_poliedro.normalizar(e.aviso):
                    self.captarError('', f'Aviso de Poliedro al activar: {e.aviso}')
                    return
                rechazados.append(correo)
                self.ventana_informacion.write(f'⚠️ Poliedro respondió "{e.aviso}" para {correo}. Reintentando...')
                time.sleep(2)
                continue

            if not msisdn:
                # El QR ya se aceptó: la porta pudo quedar hecha. Se marca error para no repetirla sin revisar.
                self._guardar_html('porta_esim_sin_msisdn')
                self.captarError('', f'No salió el MSISDN después de {TIMEOUT_MSISDN_ESIM} s; revise en Poliedro antes de reintentar')
                return

            self.pagina = 6
            self.msisdn = msisdn
            self.excel.guardar(self.contador, 'MSISDN', msisdn, destino=self.excel_path)
            self._guardar_id_solicitud()
            mensaje = str(round(time.time() - self.start_time, 2))
            if rechazados:
                mensaje += f' | QR enviado a {correo} (Poliedro rechazó antes: {", ".join(dict.fromkeys(rechazados))})'
            self.excel.guardar(self.contador, 'MENSAJE', mensaje, destino=self.excel_path)
            self.ventana_informacion.write(f'{self.min} portado con eSIM, MSISDN {msisdn}')
            self._volver_a_captura()
            self.contador += 1
            return

        # Sin MSISDN='error': el rechazo puede ser pasajero y la fila se reintenta en otra corrida
        self._dejar_pendiente(f'Poliedro rechazó el buzón de todos los correos del QR: {", ".join(correos)}')

    def _esperar_msisdn_esim(self):
        """Acepta el recuadro de portabilidad y devuelve el MSISDN, o None si no sale a tiempo.

        No sale de la página (salir a mitad de la activación la interrumpe).
        Lanza AvisoPoliedro si Poliedro muestra un alert.
        """
        browser = self.portas.browser
        fin = time.time() + TIMEOUT_MSISDN_ESIM
        while time.time() < fin:
            aviso = esim_poliedro.leer_alerta(browser)
            if aviso:
                raise esim_poliedro.AvisoPoliedro(aviso)
            try:
                if not getattr(self, 'id_solicitud', None):
                    # El ID de solicitud está en el recuadro de portabilidad: se lee antes de darle Aceptar
                    self.id_solicitud = esim_poliedro.leer_id_solicitud(browser)
                esim_poliedro.aceptar_recordatorio_porta(browser)
                msisdn = esim_poliedro.leer_msisdn(browser)
                if msisdn:
                    return msisdn
            except Exception:
                pass
            time.sleep(2)
        return None

    def _guardar_id_solicitud(self):
        """Guarda el ID de solicitud de la porta en la columna ID SOLICITUD (se crea sola).

        Nunca hace fallar la fila: la porta ya está hecha y el MSISDN guardado.
        """
        try:
            if not getattr(self, 'id_solicitud', None):
                self.id_solicitud = esim_poliedro.leer_id_solicitud(self.portas.browser)
            if self.id_solicitud:
                self.excel.guardar(self.contador, COLUMNA_ID_SOLICITUD, self.id_solicitud, destino=self.excel_path)
            else:
                self.ventana_informacion.write(f'⚠️ {self.min}: no se encontró el ID de solicitud en la pantalla')
        except Exception as e:
            self.ventana_informacion.write(f'⚠️ {self.min}: no se pudo guardar el ID de solicitud ({e})')

    def _dejar_pendiente(self, mensaje):
        """Guarda el mensaje sin marcar MSISDN, para que la fila se reintente en otra corrida."""
        self.ventana_informacion.write(f'{self.min} {mensaje}')
        self.excel.guardar(self.contador, 'MENSAJE', mensaje, destino=self.excel_path)
        self._volver_a_captura()
        self.contador += 1

    def _celda(self, columna, i):
        """Valor de la fila, o '' si la columna no existe (plantilla vieja) o está vacía."""
        if columna not in self.excel.excel.columns:
            return ''
        return esim_poliedro.primero(self.excel.excel[columna][i])

    def _agregar_columna_correo_qr(self):
        """Agrega la columna CORREO QR después de CORREO si el Excel del operario no la tiene."""
        if self._excel_abierto():
            self.ventana_informacion.write(f'⚠️ Cierre el Excel de portas para agregar la columna {COLUMNA_CORREO_QR}.')
            return
        try:
            libro = load_workbook(self.excel_path)
            hoja = libro.worksheets[0]
            encabezados = [str(c.value).strip() if c.value is not None else '' for c in hoja[1]]
            if COLUMNA_CORREO_QR in encabezados:
                return
            if 'CORREO' in encabezados:
                posicion = encabezados.index('CORREO') + 2
                estilo = copy(hoja.cell(row=1, column=posicion - 1)._style)
            else:
                posicion = len(encabezados) + 1
                estilo = None
            hoja.insert_cols(posicion)
            celda = hoja.cell(row=1, column=posicion, value=COLUMNA_CORREO_QR)
            if estilo is not None:
                celda._style = estilo
            libro.save(self.excel_path)
            self.ventana_informacion.write(f'Plantilla actualizada, columna nueva: {COLUMNA_CORREO_QR}')
        except Exception as e:
            self.ventana_informacion.write(f'⚠️ No se pudo agregar la columna {COLUMNA_CORREO_QR}: {e}')

    def _excel_abierto(self):
        """True si Excel tiene el archivo abierto (Windows lo bloquea para escritura)."""
        try:
            with open(self.excel_path, 'r+b'):
                return False
        except PermissionError:
            return True
        except Exception:
            return False

    def _guardar_html(self, nombre):
        """Guarda el HTML actual junto a la plantilla, para ajustar selectores si algo falla."""
        try:
            ruta = os.path.join(os.path.dirname(self.excel_path),
                                f'html_{nombre}_{datetime.now():%Y%m%d_%H%M%S}.html')
            with open(ruta, 'w', encoding='utf-8') as archivo:
                archivo.write(self.portas.browser.page_source or '')
            self.ventana_informacion.write(f'HTML guardado en {ruta}')
        except Exception:
            pass

    def captarError(self, path, mensaje=None):
        if mensaje == None:
            validado = self.portas.read(path)
        else:
            validado = mensaje
        self.ventana_informacion.write(f'{self.min} {validado}')
        self.excel.guardar(self.contador, 'MENSAJE', validado, destino=self.excel_path)
        self.excel.guardar(self.contador,'MSISDN','error', destino=self.excel_path)
        self._volver_a_captura()
        self.contador += 1
    
    # ---------------------------------------------------------------------
    # Salida de cada fila y fallos
    # ---------------------------------------------------------------------

    def _registrar_fallo(self, e):
        """Fallo de una fila: guarda el paso y el motivo real y vuelve a CaptureData.

        Antes de Activar la porta no se envió: la fila queda sin MSISDN para repetirla.
        Después de Activar pudo enviarse: MSISDN = error para revisarla en Poliedro.
        """
        paso = getattr(self, 'paso', '') or 'sin paso'
        if isinstance(e, ErrorPaso):
            detalle = str(e)
            sin_aviso = 'sin aviso' in e.detalle
        else:
            texto = (str(e) or type(e).__name__).strip().splitlines()[0][:200]
            detalle = f'{paso}: {type(e).__name__}: {texto}'
            sin_aviso = True
        if sin_aviso:
            self._guardar_html(f'error_{paso}')
        if getattr(self, 'activar_pulsado', False):
            detalle += ' | Se dio clic en Activar: revise en Poliedro antes de reintentar'
            self.excel.guardar(self.contador, 'MSISDN', 'error', destino=self.excel_path)
        self.excel.guardar(self.contador, 'MENSAJE', detalle, destino=self.excel_path)
        self.ventana_informacion.write(f'⚠️ {self.min} {detalle}')
        self._volver_a_captura()
        self.contador += 1

    def _volver_a_captura(self):
        """Deja el navegador en CaptureData con el acceso 290, listo para la siguiente fila.

        Va directo por URL (como PRE-SIM). Solo si eso falla usa el reinicio por el menú.
        """
        try:
            esim_poliedro.leer_alerta(self.portas.browser)
            self.portas.selectPage(traffic_url("/CaptureData"))
            if not self.wait_for_loading():
                raise Exception('Timeout cargando CaptureData')
            self.poliedro.seleccionAcceso('290', start=False)
            if not self.wait_for_loading():
                raise Exception('Timeout cargando el acceso 290')
            fin = time.time() + 20
            while not self.portas.browser.find_elements_by_xpath(XPATH_PAGINA_CAPTURA):
                if time.time() > fin:
                    raise Exception('No cargó el formulario del acceso 290')
                time.sleep(1)
            return
        except PermissionError:
            raise
        except Exception as e:
            texto = (str(e) or type(e).__name__).strip().splitlines()[0][:150]
            self.ventana_informacion.write(f'⚠️ No se pudo volver directo a CaptureData ({texto}); se entra de nuevo por el menú')
        self.reinicio()

    def _esperar_pagina(self, xpath_siguiente, timeout=TIMEOUT_PASO):
        """Confirma que Poliedro pasó a la página siguiente después de dar Siguiente.

        Lanza ErrorPaso (con el aviso de Poliedro) si no avanzó, si salió del flujo
        (menú de Poliedro o 404), y SessionExpiredError si cayó al login.
        """
        browser = self.portas.browser
        inicio = time.time()
        while True:
            aviso = esim_poliedro.leer_alerta(browser)
            if aviso:
                raise ErrorPaso(self.paso, aviso)
            try:
                if browser.find_elements_by_xpath(xpath_siguiente):
                    return
            except Exception:
                pass
            if self._looks_like_login_page():
                raise SessionExpiredError(f'Sesión expirada en {self.paso}')
            url = (browser.current_url or '').lower()
            if 'pol_menu' in url or self._es_404():
                raise ErrorPaso(self.paso, f'Poliedro salió del flujo ({browser.current_url})')
            espera = time.time() - inicio
            if espera >= 5:
                avisos = self._avisos_en_pagina()
                if avisos:
                    raise ErrorPaso(self.paso, avisos)
            if espera >= timeout:
                raise ErrorPaso(self.paso, f'no avanzó en {timeout} s (sin aviso de Poliedro)')
            time.sleep(1)

    def _avisos_en_pagina(self):
        """Textos de error visibles en la página (sin repetir), o ''."""
        textos = []
        try:
            for selector in SELECTORES_AVISOS:
                for elemento in self.portas.browser.find_elements_by_css_selector(selector):
                    try:
                        texto = ' '.join((elemento.text or '').split())
                    except Exception:
                        continue
                    if texto and texto not in textos and elemento.is_displayed():
                        textos.append(texto)
        except Exception:
            pass
        return '; '.join(textos)[:300]

    def _es_404(self):
        try:
            titulo = (self.portas.browser.title or '').lower()
            cuerpo = (self.portas.browser.find_element_by_tag_name('body').text or '')[:500].lower()
        except Exception:
            return False
        return '404' in titulo or ('404' in cuerpo and ('not found' in cuerpo or 'no se encontr' in cuerpo or 'no encontrad' in cuerpo))

    def reinicio(self):
        """Último recurso para volver al acceso 290: por el menú y, si hace falta, con login de nuevo."""
        try:
            self.poliedro.reinicio()
        except:
            try:
                texto_pantalla = self.portas.read('titlesHeaderMainContent', 'id')
                if 'Si va a dejar de utilizar el Módulo' not in texto_pantalla:
                    raise Exception('Error al reiniciar, no se pudo leer el texto de la pantalla')
            except:
                self.poliedro_login_service = None
                if not self.login():
                    self.ventana_informacion.write('❌ Error en login, verifique sus credenciales')
                    self.on_of(True)
                    raise Exception("Error crítico: Fallo en login de Poliedro")

                time.sleep(2)
                try:
                    try:
                        if not self.tropas.get():
                            self.portas.click('/html/body/div/div[2]/section/div/div[1]/aside/nav/div[2]/ul/li[last()]/a')
                    except:
                        pass
                    time.sleep(1)
                    self.portas.click('/html/body/div/div[2]/section/div/div[1]/aside/nav/div[2]/ul/li[13]/a')
                    time.sleep(1)
                    self.poliedro.seleccionAcceso('290')
                except Exception as e:
                    return

    def login(self):
        """Inicia sesión en Poliedro con el perfil tomado al pulsar START (ver modal_credenciales)."""
        self.poliedro_login_service, ok = poliedro_login_service.iniciar_sesion(
            getattr(self, 'poliedro_login_service', None), self.portas, self.ventana_informacion,
            self.perfil, 'PORTAS')
        return ok
    
    def inicializar_login_service(self):
        """Crea el servicio de login si no existe (lo usan las verificaciones de sesión)."""
        if not getattr(self, 'poliedro_login_service', None):
            self.poliedro_login_service = poliedro_login_service.preparar_login(
                None, self.portas, self.ventana_informacion, self.perfil, 'PORTAS')

    def _looks_like_login_page(self) -> bool:
        """Heurística rápida por HTML para saber si nos devolvieron al login."""
        try:
            html = self.portas.retornarHtml()
            return "botonLoginhomePoliedro" in str(html)
        except Exception:
            return False

    def verificar_sesion_activa(self) -> bool:
        """
        Verifica si la sesión sigue viva; si expiró, hace re-login automático.

        Importante: este método **sí** ejecuta el flujo normal de login (incluye OTP),
        porque delega en LoginService.login_automatico().
        """
        try:
            if not self.poliedro_login_service:
                self.inicializar_login_service()

            # 1) Si el servicio sabe validar sesión, úsalo
            if self.poliedro_login_service and hasattr(self.poliedro_login_service, "validar_sesion_activa"):
                try:
                    if self.poliedro_login_service.validar_sesion_activa():
                        return True
                except Exception:
                    # Si falla la validación, igual intentamos recuperar
                    pass

            # 2) Fallback por HTML
            if not self._looks_like_login_page():
                # No parece login; asumimos que la sesión está viva
                return True

            # 3) Re-login completo
            self.poliedro_login_service = None
            if not self.login():
                return False

            # 4) Volver al módulo Portabilidad (290)
            time.sleep(1)
            try:
                if not self.tropas.get():
                    try:
                        self.portas.click('/html/body/div/div[2]/section/div/div[1]/aside/nav/div[2]/ul/li[last()]/a')
                    except Exception:
                        pass
                self.poliedro.seleccionAcceso('290')
                self.wait_for_loading()
            except Exception:
                # Si falla la navegación, el flujo principal lo manejará
                pass

            return True

        except Exception:
            return False

    def _run_with_relogin(self, fn, *, max_retries=2, context: str = ""):
        """Ejecuta fn() y si la sesión expiró, hace re-login y reintenta."""
        intentos = 0
        while True:
            try:
                return fn()
            except SessionExpiredError as e:
                intentos += 1
                msg = f"🔐 {e}. Reintentando login automático"
                if context:
                    msg += f" ({context})"
                msg += f"... ({intentos}/{max_retries})"
                self.ventana_informacion.write(msg)

                if intentos >= max_retries:
                    raise
                if not self.verificar_sesion_activa():
                    raise Exception("Error crítico: Fallo en login de Poliedro")
    
    def wait_for_loading(self, timeout=120, sleep_interval=1, portas=True):
        """
        Método reutilizable para esperar que termine la carga.
        
        Args:
            timeout (int): Tiempo máximo de espera en segundos
            sleep_interval (float): Intervalo entre verificaciones
            portas (bool): True para usar self.portas, False para self.poliedro

        Returns:
            bool: True si terminó la carga, False si hubo timeout
        """
        
        start_time = time.time()
        while time.time() - start_time < timeout:
            try:
                # 0) Corte temprano: si nos devolvieron al login, no sigas esperando "loading"
                if self.poliedro_login_service and hasattr(self.poliedro_login_service, "validar_sesion_activa"):
                    try:
                        if not self.poliedro_login_service.validar_sesion_activa():
                            raise SessionExpiredError("Sesión expirada: redirigido al login")
                    except SessionExpiredError:
                        raise
                    except Exception:
                        # Si falla la validación, seguimos y dejamos que otras heurísticas detecten
                        pass

                if self._looks_like_login_page():
                    raise SessionExpiredError("Sesión expirada: pantalla de login detectada")

                if portas:
                    try:
                        loading_style = self.portas.style('loading', 'id')
                    except Exception:
                        loading_style = self.poliedro.style('loading', 'id')
                else:
                    loading_style = self.poliedro.style('loading', 'id')
                if "display: none" in loading_style:
                    return True
                elif "display: block" in loading_style:
                    print(f'Loading... ({time.time() - start_time:.1f}s)')
                else:
                    print(f'Loading style no reconocido: {loading_style}')
                    return True # Asumir que terminó si no se puede leer el estilo
            except SessionExpiredError:
                raise

            except Exception:
                # Si no puede leer el estilo, asumir que terminó la carga
                return True
                
            time.sleep(sleep_interval)
        
        return False  # Timeout
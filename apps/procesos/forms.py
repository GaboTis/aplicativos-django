from django import forms


class Form931(forms.Form):
    sueldo = forms.FileField(label="Archivo Sueldo")
    aguinaldo = forms.FileField(label="Archivo Aguinaldo", required=False)
    tope = forms.DecimalField(label="Límite", required=False, decimal_places=2)


class FormCAS(forms.Form):
    nomina = forms.FileField(label="Archivo a procesar")


class FormCAS2(forms.Form):
    cas = forms.FileField(label="Archivo enviado por CAS")
    prestamo = forms.FileField(label="Archivo Prestamo Descontado")


class FormLimpiarCas(forms.Form):
    crudo = forms.FileField(label="Reporte impreso de la CAS (crudo)",
                            help_text="El listado con páginas y encabezados; se limpia y queda la nómina.")
    padron = forms.FileField(label="Padrón de personal (Excel, opcional)", required=False,
                             help_text="Union todo YYMM.xlsx o PLANILLA PERSONAL: aporta CBU, "
                                       "CUIL, sexo, edad y antigüedad para el PEE.")
    liquidacion = forms.FileField(label="Liquidación mensual (Excel, opcional)", required=False,
                                  help_text="CAS YYMM.xlsx con NETO DE COBRO y ASIG FAM: los "
                                            "importes finales del PEE salen de acá.")


class FormObraSocial(forms.Form):
    cds = forms.FileField(label="Archivo CDS")
    ordenes = forms.FileField(label="Archivo Órdenes Descontadas")

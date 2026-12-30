import logging
import uuid

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import redirect, render

from apps.cuentas.roles import usuario_tiene_modulo

from .forms import Form931, FormCAS, FormCAS2, FormLimpiarCas, FormObraSocial
from .models import RegistroProceso
from .services import cas, cas2, form931, limpiar_cas, mssql, obra_social, padron

logger = logging.getLogger(__name__)

MODULOS = {
    "931": {"titulo": "AFIP 931", "descripcion": "Formulario 931 (sueldos + aguinaldo)", "view": "procesos:afip"},
    "cas": {"titulo": "CAS — Informe", "descripcion": "Caja de Acción Social (PEE)", "view": "procesos:cas"},
    "limpiar_cas": {"titulo": "CAS — Limpiar crudo", "descripcion": "Limpia el reporte impreso, lo cruza con el padrón y la liquidación y genera el PEE de 160 columnas", "view": "procesos:limpiar_cas"},
    "cas2": {"titulo": "CAS — Descuentos", "descripcion": "Descuentos de la Caja de Acción Social (ADP)", "view": "procesos:cas2"},
    "obra_social": {"titulo": "Obra Social", "descripcion": "Archivo CDS + órdenes descontadas (ADS)", "view": "procesos:obra_social"},
    "usuarios": {"titulo": "Usuarios", "descripcion": "Administrar usuarios y roles", "view": "cuentas:usuarios"},
}


def modulo_requerido(modulo):
    """Decorador: solo usuarios con acceso al módulo (grupo o superuser)."""

    def deco(view_func):
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect(settings.LOGIN_URL)
            if not usuario_tiene_modulo(request.user, modulo):
                messages.error(request, "No tenés acceso a este módulo.")
                return redirect("procesos:inicio")
            return view_func(request, *args, **kwargs)

        return wrapper

    return deco


def _descargar(content: bytes, filename: str) -> HttpResponse:
    # El PEE se escribe en latin-1 (igual que el Node original, que usaba "ascii"):
    # ASCII puro es idéntico y las Ñ/Ü viajan como 0xD1/0xDC.
    response = HttpResponse(content, content_type="text/plain; charset=iso-8859-1")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def _registrar(request, modulo, filename, content):
    RegistroProceso.objects.create(
        usuario=request.user,
        modulo=modulo,
        archivo=filename,
        lineas=len(content.split(b"\r\n")) - 1,
    )


@login_required
def inicio(request):
    modulos = [
        {"clave": m, **MODULOS[m]}
        for m in MODULOS
        if usuario_tiene_modulo(request.user, m)
    ]
    registros = RegistroProceso.objects.filter(usuario=request.user)[:10]
    return render(request, "procesos/inicio.html", {"modulos": modulos, "registros": registros})


@modulo_requerido("931")
def afip(request):
    if request.method == "POST":
        form = Form931(request.POST, request.FILES)
        if form.is_valid():
            sueldo = request.FILES["sueldo"].read().decode("utf-8", errors="replace")
            aguinaldo_file = request.FILES.get("aguinaldo")
            aguinaldo = aguinaldo_file.read().decode("utf-8", errors="replace") if aguinaldo_file else None
            tope = form.cleaned_data.get("tope")
            content = form931.process(sueldo, aguinaldo, str(tope) if tope is not None else None)
            _registrar(request, "931", form931.output_filename(), content)
            messages.success(request, "Archivo 931 generado.")
            return _descargar(content, form931.output_filename())
    else:
        form = Form931()
    return render(request, "procesos/modulo.html", {"form": form, "modulo": MODULOS["931"]})


@modulo_requerido("cas")
def cas_view(request):
    if request.method == "POST":
        form = FormCAS(request.POST, request.FILES)
        if form.is_valid():
            nomina = request.FILES["nomina"].read().decode("utf-8", errors="replace")
            try:
                records = mssql.fetch_records(cas.QUERY)
            except Exception as exc:  # SQL Server inaccesible
                messages.error(request, f"No se pudo consultar la base de datos: {exc}")
                return render(request, "procesos/modulo.html", {"form": form, "modulo": MODULOS["cas"]})
            if not records:
                messages.error(request, "No se pudo consultar la base de datos (sin registros).")
                return render(request, "procesos/modulo.html", {"form": form, "modulo": MODULOS["cas"]})
            content, filename, no_match = cas.generate(nomina, records)
            if no_match:
                log_file = settings.LOG_DIR / f"no_match_on_{filename}"
                with log_file.open("a", encoding="utf-8") as fh:
                    fh.write("".join(no_match))
                messages.warning(request, f"{len(no_match)} líneas sin coincidencia (ver log).")
            _registrar(request, "cas", filename, content)
            messages.success(request, "Archivo CAS generado.")
            return _descargar(content, filename)
    else:
        form = FormCAS()
    return render(request, "procesos/modulo.html", {"form": form, "modulo": MODULOS["cas"]})


def _miles(n) -> str:
    """1234 → '1.234' (formato argentino para las tarjetas de resumen)."""
    try:
        return f"{int(n):,}".replace(",", ".")
    except (TypeError, ValueError):
        return str(n)


def _tiles(stats: dict) -> list[dict]:
    """Tarjetas de resumen que se muestran arriba de la comparación."""
    tiles = [
        {"label": "Mes", "value": stats.get("mes", "—"), "note": "del reporte", "small": True,
         "tone": "warn" if stats.get("mes") == "sin detectar" else ""},
        {"label": "Registros", "value": _miles(stats.get("registros", 0)),
         "note": "líneas de nómina"},
        {"label": "PEE", "value": _miles(stats.get("pee_lineas", stats.get("registros", 0))),
         "note": "líneas × 160 columnas"},
        {"label": "Páginas", "value": _miles(stats.get("paginas", 0)), "note": "del crudo"},
    ]
    if stats.get("sin_padron"):
        tiles.append({"label": "Padrón", "value": "—", "note": "no cargado", "tone": "warn"})
        return tiles
    note, faltantes = "personas", []
    if stats.get("sin_cuil"):
        faltantes.append(f"{stats['sin_cuil']} sin CUIL")
    if stats.get("sin_cbu"):
        faltantes.append(f"{stats['sin_cbu']} sin CBU")
    if faltantes:
        note = "personas · " + " · ".join(faltantes)
    tone = "warn" if faltantes else ""
    if stats.get("no_match"):
        note += f" · {_miles(stats['no_match'])} fuera del PEE"
        tone = "warn"
    tiles.append({"label": "Padrón", "value": _miles(stats.get("padron_registros", 0)),
                  "note": note, "tone": tone})
    if stats.get("liquidacion_registros"):
        tiles.append({"label": "Liquidación", "value": _miles(stats["liquidacion_registros"]),
                      "note": "NETO DE COBRO"})
    return tiles


def _render_limpiar_form(request, form):
    return render(request, "procesos/limpiar_cas.html", {
        "form": form,
        "modulo": MODULOS["limpiar_cas"],
        "hay_resultado": bool(request.session.get("limpiar_cas")),
    })


@modulo_requerido("limpiar_cas")
def limpiar_cas_view(request):
    if request.method == "POST":
        form = FormLimpiarCas(request.POST, request.FILES)
        if form.is_valid():
            raw = request.FILES["crudo"].read()
            nomina, _, stats = limpiar_cas.limpiar(raw)
            if not nomina:
                messages.error(request, "No se encontraron registros de nómina en el archivo "
                                       "(¿es el reporte impreso de la CAS?).")
                return _render_limpiar_form(request, form)
            nomina_texto = nomina.decode("utf-8")
            crudo_texto = limpiar_cas.crudo_visible(raw)

            archivo_liquidacion = request.FILES.get("liquidacion")
            liquidacion = {}
            if archivo_liquidacion:
                try:
                    liquidacion, stats_liq = padron.leer_liquidacion(archivo_liquidacion.read())
                except Exception as exc:  # xlsx ilegible o corrupto
                    logger.warning("limpiar_cas: liquidación ilegible: %s", exc)
                    liquidacion, stats_liq = {}, {"error": "el archivo no es un Excel válido"}
                if not liquidacion:
                    messages.error(
                        request,
                        "No se pudo leer la liquidación: "
                        f"{stats_liq.get('error', 'sin registros')}. "
                        "Usá el CAS YYMM.xlsx con LEGAJO y NETO DE COBRO.")
                    return _render_limpiar_form(request, form)
                stats["liquidacion_registros"] = len(liquidacion)

            archivo_padron = request.FILES.get("padron")
            if archivo_padron:
                try:
                    records, stats_padron = padron.leer_padron(archivo_padron.read())
                except Exception as exc:  # xlsx ilegible o corrupto
                    logger.warning("limpiar_cas: padrón ilegible: %s", exc)
                    records, stats_padron = [], {"error": "el archivo no es un Excel válido"}
                if not records:
                    messages.error(
                        request,
                        "No se pudo leer el padrón: "
                        f"{stats_padron.get('error', 'sin registros')}. "
                        "Usá el Union todo o la PLANILLA PERSONAL en XLSX.")
                    return _render_limpiar_form(request, form)
                content, filename, no_match = limpiar_cas.generar_pee(
                    nomina_texto, records, liquidacion or None)
                if no_match:
                    log_file = settings.LOG_DIR / f"no_match_on_{filename}"
                    with log_file.open("a", encoding="utf-8") as fh:
                        fh.write("".join(no_match))
                stats.update({"no_match": len(no_match), "padron_registros": len(records),
                              "sin_cuil": stats_padron.get("sin_cuil", 0),
                              "sin_cbu": stats_padron.get("sin_cbu", 0), "sin_padron": False})
            else:
                content = limpiar_cas.generar_pee_sin_padron(nomina_texto, liquidacion or None)
                filename = cas.output_filename()
                stats.update({"sin_padron": True, "no_match": 0})

            stats["pee_lineas"] = content.count(b"\r\n")
            stats["crudo_lineas"] = len([l for l in crudo_texto.split("\n") if l.strip()])
            stats["con_liquidacion"] = bool(liquidacion)

            # El resultado se guarda en disco (puede ser grande); en la sesión solo un token.
            token = uuid.uuid4().hex
            destino = settings.TMP_DIR / "limpiar_cas"
            destino.mkdir(parents=True, exist_ok=True)
            (destino / f"{token}.txt").write_bytes(content)
            (destino / f"{token}.crudo").write_text(crudo_texto, encoding="utf-8")
            request.session["limpiar_cas"] = {
                "token": token,
                "nombre": filename,
                "stats": stats,
            }
            mensaje = f"PEE generado: {_miles(stats['pee_lineas'])} líneas · mes: {stats['mes']}."
            if stats.get("sin_padron"):
                mensaje += " Sin padrón: CBU/CUIL/edad quedaron vacíos."
            elif stats.get("no_match"):
                mensaje += f" {stats['no_match']} legajos sin padrón (ver log)."
            messages.success(request, mensaje)
            return redirect("procesos:limpiar_cas_resultado")
    else:
        form = FormLimpiarCas()
    return _render_limpiar_form(request, form)


def _resultado_de_sesion(request):
    """Lee el resultado guardado en disco a partir del token de sesión."""
    datos = request.session.get("limpiar_cas")
    if not datos:
        return None
    destino = settings.TMP_DIR / "limpiar_cas"
    contenido_path = destino / f"{datos['token']}.txt"
    crudo_path = destino / f"{datos['token']}.crudo"
    if not contenido_path.exists():
        return None
    stats = datos["stats"]
    try:
        limpio = contenido_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        limpio = contenido_path.read_text(encoding="latin-1")
    crudo = crudo_path.read_text(encoding="utf-8") if crudo_path.exists() else ""
    stats.setdefault("pee_lineas", limpio.count("\r\n") or len([l for l in limpio.split("\n") if l]))
    stats.setdefault("crudo_lineas", len([l for l in crudo.split("\n") if l.strip()]))
    stats.setdefault("con_liquidacion", bool(stats.get("liquidacion_registros")))
    stats["pee_lineas_fmt"] = _miles(stats["pee_lineas"])
    stats["crudo_lineas_fmt"] = _miles(stats["crudo_lineas"])
    return {
        "stats": stats,
        "nombre": datos["nombre"],
        "token": datos["token"],
        "crudo_visible": crudo,
        "limpio": limpio,
        "tiles": _tiles(stats),
    }


@modulo_requerido("limpiar_cas")
def limpiar_cas_resultado(request):
    resultado = _resultado_de_sesion(request)
    if not resultado:
        messages.info(request, "No hay un procesamiento activo: subí el archivo crudo.")
        return redirect("procesos:limpiar_cas")
    return render(request, "procesos/limpiar_cas.html", {
        "modulo": MODULOS["limpiar_cas"],
        "resultado": resultado,
    })


@modulo_requerido("limpiar_cas")
def limpiar_cas_exportar(request):
    formato = request.GET.get("formato", "txt")
    resultado = _resultado_de_sesion(request)
    if not resultado or formato not in ("txt", "docx", "pdf"):
        messages.error(request, "No hay resultado para exportar o el formato no es válido.")
        return redirect("procesos:limpiar_cas")
    contenido = (settings.TMP_DIR / "limpiar_cas" / f"{resultado['token']}.txt").read_bytes()
    titulo = f"CAS — Nómina limpia ({resultado['stats'].get('mes', '')})"
    try:
        contenido_salida = limpiar_cas.exportar(contenido, formato, titulo)
    except Exception as exc:  # dependencias de exportación no disponibles
        messages.error(request, f"No se pudo exportar a {formato}: {exc}")
        return redirect("procesos:limpiar_cas_resultado")
    nombre = limpiar_cas.nombre_para(formato, resultado["nombre"])
    _registrar(request, "limpiar_cas", nombre, contenido)
    tipos = {
        "txt": "text/plain; charset=iso-8859-1",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "pdf": "application/pdf",
    }
    response = HttpResponse(contenido_salida, content_type=tipos[formato])
    response["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return response


@modulo_requerido("cas2")
def cas2_view(request):
    if request.method == "POST":
        form = FormCAS2(request.POST, request.FILES)
        if form.is_valid():
            xdesc = request.FILES["cas"].read().decode("utf-8", errors="replace")
            desc = request.FILES["prestamo"].read().decode("utf-8", errors="replace")
            content = cas2.process(xdesc, desc)
            _registrar(request, "cas2", cas2.output_filename(), content)
            messages.success(request, "Archivo de descuentos generado.")
            return _descargar(content, cas2.output_filename())
    else:
        form = FormCAS2()
    return render(request, "procesos/modulo.html", {"form": form, "modulo": MODULOS["cas2"]})


@modulo_requerido("obra_social")
def obra_social_view(request):
    if request.method == "POST":
        form = FormObraSocial(request.POST, request.FILES)
        if form.is_valid():
            xdesc = request.FILES["cds"].read().decode("utf-8", errors="replace")
            desc = request.FILES["ordenes"].read().decode("utf-8", errors="replace")
            content = obra_social.process(xdesc, desc)
            _registrar(request, "obra_social", obra_social.output_filename(), content)
            messages.success(request, "Archivo de obra social generado.")
            return _descargar(content, obra_social.output_filename())
    else:
        form = FormObraSocial()
    return render(request, "procesos/modulo.html", {"form": form, "modulo": MODULOS["obra_social"]})

import uuid
from uuid import uuid4
import itertools
import strawberry
from datetime import date, datetime
import base64
import binascii
import re
from pathlib import Path
from schemas import DepositoInput, DepositoResponse

JPEG_MAGIC = b"\xff\xd8\xff"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
STORAGE_DIR = Path("storage/fotos_clientes")

@strawberry.type
class Query:
    @strawberry.field
    def comprobarConectividad(self, sucursal: str) -> str:
        return f"Conectividad comprobada para la sucursal: {sucursal}"

    @strawberry.field
    def consultarTipoCambio(self, moneda: str) -> float:
        # Aquí puedes implementar la lógica para consultar el tipo de cambio.
        # Simplicidad, devolveremos un valor fijo
        if moneda == "USD":
            return 3.4 # Tipo de cambio ficticio para USD
        elif moneda == "EUR":
            return 4.00 # Tipo de cambio ficticio para EUR
        else:
            return 1 # Tipo de cambio desconocido

    @strawberry.field
    def validacionFechaVencimiento(self, fecha: date) -> str:
        fechaLimite = date(2026, 12, 3)
        if fecha > fechaLimite:
            return False
        else:
            return True

    @strawberry.field
    def resumenTransaccion(self, codigos: list[str]) -> list[str]:
        status = True
        transactionList : list[str] = []
        for codigo in codigos or []:
            if codigo is None:
                continue
            statusName = "PROCESADO" if status == True else "RECHAZADO"
            status = not status
            item = f"{codigo} : {statusName}"
            transactionList.append(item);
        return transactionList

    @strawberry.field
    def emisionEstadoCuenta(self, numeroCuenta: str, periodo: str) -> str:
        cuenta_limpia = (numeroCuenta or "").strip()
        periodo_limpio = (periodo or "").strip()

        if not cuenta_limpia:
            raise Fault(faultcode="Client", faultstring="El número de cuenta es obligatorio.")

        if not re.fullmatch(r"\d{2}/\d{4}|\d{4}-\d{2}", periodo_limpio):
            raise Fault(
                faultcode="Client",
                faultstring="El período debe tener formato MM/YYYY o YYYY-MM.",
            )

        pdf_bytes = _build_pdf_bytes(cuenta_limpia, periodo_limpio)
        return base64.b64encode(pdf_bytes).decode("ascii")

@strawberry.type
class Mutation:
    @strawberry.mutation
    def generacionTicketTurno(self, idVentanilla: int) -> int:
        generator = itertools.count(start=100, step=1)
        numTicket = next(generator) + idVentanilla
        return numTicket

    @strawberry.mutation
    def procesamientoDepositoComplejo(self, datos: DepositoInput) -> DepositoResponse:
        transactionId = f"TR2026-{uuid.uuid4().hex[:8].upper()}"

        currentAmount = 1500.00
        standarLimit = 10000.00
        preferredLimit = 50000.00
        if not (datos.cuentaOrigen or "").strip():
            return DepositoResponse(
                idTransaccion = transactionId,
                nuevoSaldo = currentAmount,
                estado = "RECHAZADO",
                mensaje = "La cuenta de origen es obligatoria"
            )

        if datos.monto is None or datos.monto <= 0:
            return DepositoResponse(
                idTransaccion = transactionId,
                nuevoSaldo = currentAmount,
                estado = "RECHAZADO",
                mensaje = "El monto a depositar debe ser mayor que cero."
            )

        maxLimit = preferredLimit if datos.esPreferencial else standarLimit
        if datos.monto > maxLimit:
            profile = "Preferencial" if datos.esPreferencial else "Estándar"
            return DepositoResponse(
                idTransaccion = transactionId,
                nuevoSaldo = currentAmount,
                estado = "RECHAZADO",
                mensaje = f"El monto {currentAmount:.2f} excede el límite {profile} permitido {maxLimit:.2f}."
            )

        return DepositoResponse(
            idTransaccion = transactionId,
            nuevoSaldo = round(currentAmount + datos.monto, 2),
            estado = "APROBADO",
            mensaje = f"Depósito de {currentAmount:.2f} registrado en la cuenta {datos.cuentaOrigen}."
        )

    @strawberry.mutation
    def envioFotoCliente(self, dni: str, imagen_base64: str) -> str:
        dni_limpio = (dni or "").strip()
        if not dni_limpio:
            return "ERROR | DNI obligatorio."

        if not imagen_base64 or not imagen_base64.strip():
            return f"ERROR | DNI: {dni_limpio} | Imagen Base64 vacía."

        # Si el cliente envía prefijo tipo "data:image/jpeg;base64,...", lo limpiamos
        raw_b64 = imagen_base64.strip()
        if "," in raw_b64 and raw_b64.startswith("data:"):
            raw_b64 = raw_b64.split(",", 1)[1]

        try:
            imagen_bytes = base64.b64decode(raw_b64, validate=True)
        except (binascii.Error, ValueError):
            return f"ERROR | DNI: {dni_limpio} | Cadena Base64 inválida."

        if not imagen_bytes:
            return f"ERROR | DNI: {dni_limpio} | Contenido de imagen vacío."

        # Detectar extensión según cabecera real del archivo
        if imagen_bytes.startswith(JPEG_MAGIC):
            extension = "jpg"
        elif imagen_bytes.startswith(PNG_MAGIC):
            extension = "png"
        else:
            return (
                f"ERROR | DNI: {dni_limpio} | "
                "Formato no soportado (solo se admite JPEG o PNG)."
            )

        STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        foto_id = f"{dni_limpio}_{uuid4().hex[:12]}"
        ruta_archivo = STORAGE_DIR / f"{foto_id}.{extension}"
        ruta_archivo.write_bytes(imagen_bytes)

        peso_bytes = len(imagen_bytes)
        peso_kb = peso_bytes / 1024

        return (
            f"CONFIRMADO | DNI: {dni_limpio} | "
            f"Peso: {peso_bytes} bytes ({peso_kb:.2f} KB) | "
            f"ID/Ruta: {foto_id} ({ruta_archivo.as_posix()})"
        )

    @strawberry.mutation
    def registrarTransaccion(self, sucursal: str, monto: float, moneda: str) -> str:
        # Aquí puedes implementar la lógica para registrar una transaccion
        # Por simplicidad, devolveremos un mensaje de éxito
        return f"Transacción registrada de la sucursal {sucursal} por un monto de {monto} {moneda}"

def _build_pdf_bytes(numero_cuenta: str, periodo: str) -> bytes:
    """Genera un PDF bancario básico y válido en memoria."""
    safe_cuenta = numero_cuenta.replace("(", "[").replace(")", "]")
    safe_periodo = periodo.replace("(", "[").replace(")", "]")

    lines = [
        "BT",
        "/F1 14 Tf",
        "50 750 Td",
        "(ESTADO DE CUENTA BANCARIO) Tj",
        "0 -28 Td",
        "/F1 11 Tf",
        f"(Numero de cuenta: {safe_cuenta}) Tj",
        "0 -20 Td",
        f"(Periodo consultado: {safe_periodo}) Tj",
        "0 -20 Td",
        "(Estado: EMITIDO POR CENTRAL) Tj",
        "ET",
    ]
    stream_content = "\n".join(lines).encode("latin-1", errors="replace")

    obj1 = b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    obj2 = b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
    obj3 = (
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R "
        b"/MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> "
        b"/Contents 5 0 R >>\nendobj\n"
    )
    obj4 = b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
    obj5 = (
        f"5 0 obj\n<< /Length {len(stream_content)} >>\nstream\n".encode("ascii")
        + stream_content
        + b"\nendstream\nendobj\n"
    )

    header = b"%PDF-1.4\n"
    objects = [obj1, obj2, obj3, obj4, obj5]

    offsets: list[int] = []
    current_offset = len(header)
    body = bytearray(header)

    for obj in objects:
        offsets.append(current_offset)
        body.extend(obj)
        current_offset += len(obj)

    xref_offset = current_offset
    xref_lines = [f"xref\n0 {len(objects) + 1}\n".encode("ascii")]
    xref_lines.append(b"0000000000 65535 f \n")
    for offset in offsets:
        xref_lines.append(f"{offset:010d} 00000 n \n".encode("ascii"))

    trailer = (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )

    return bytes(body) + b"".join(xref_lines) + trailer
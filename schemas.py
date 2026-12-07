import strawberry

@strawberry.input
class DepositoInput:
    cuentaOrigen: str
    monto: float
    esPreferencial: bool

@strawberry.type
class DepositoResponse:
    idTransaccion: str
    nuevoSaldo: float
    estado: str
    mensaje: str
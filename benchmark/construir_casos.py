"""Escribe los archivos de cada caso. Los resultados esperados están escritos a mano aquí.

Este script no calcula ningún resultado: solo copia entradas y resultados a benchmark/casos.
Uso: python benchmark/construir_casos.py
"""
import csv
import io
import json
import shutil
from pathlib import Path

RAIZ = Path(__file__).parent / "casos"
RAIZ_32 = Path(__file__).parent / "casos-v3.2"
CORTE = "2026-12-30"
ESTADOS = {
    "OK": "correcto", "DC": "diferencia_de_cantidad", "AI": "atributo_incorrecto",
    "SN": "saldo_negativo", "HN": "hallazgo_no_registrado", "NC": "no_contado",
    "NX": "no_conciliable", "QU": "en_cuarentena", "VA": "vacio",
}
DECL = {"C": "completa", "X": "parcial", "P": "pendiente"}
CASOS = []


def caso(nombre, que, plan, sistema, conteo, **esp):
    CASOS.append((nombre, que, plan, sistema, conteo, esp))


# posición: "A01" es del almacén W1; "W2:A01" indica otro
# plan:    "posición declaración [movimientos] [columna=valor]"   C completa, X parcial, P pendiente
# sistema: "posición sku lote uom cantidad"          lote "-" = vacío
# conteo:  igual que sistema
#          posición "?" = sin ubicación y "?:A01" = sin almacén; "VACIA" = fila con todos los campos vacíos
#          al final: @HU  %estado de stock  #vencimiento  $costo
# reg:     "posición sku lote estado"
# pos:     "posición avance ila"                     ila "-" = no evaluada; "V" al final = vacía confirmada
# comp:    "tipo grupo k [provisional]"
# cuar:    "archivo fila motivo"                     la fila 1 es el encabezado
# malcosto: filas de sistema con costo inválido
# ind:     ira, ila, cumplimiento, avance como "n/d"; un par "n/0" se muestra N/D

caso("01-todo-correcto", "Inventario completamente correcto.",
     ["A01 C", "A02 C"],
     ["A01 P001 L01 UN 10", "A01 P002 L02 UN 5", "A02 P003 L03 UN 8"],
     ["A01 P001 L01 UN 10", "A01 P002 L02 UN 5", "A02 P003 L03 UN 8"],
     ind="3/3 2/2 2/2 3/3", uni={"UN": "23/23"},
     reg=["A01 P001 L01 OK", "A01 P002 L02 OK", "A02 P003 L03 OK"], pos=["A01 C 1", "A02 C 1"])

caso("02-faltante-fisico", "Faltan 4 unidades. No hay sobrante que lo explique.",
     ["A01 C", "A02 C"],
     ["A01 P001 L01 UN 10", "A02 P002 L02 UN 5"],
     ["A01 P001 L01 UN 6", "A02 P002 L02 UN 5"],
     ind="1/2 1/2 2/2 2/2", uni={"UN": "11/15"},
     reg=["A01 P001 L01 DC", "A02 P002 L02 OK"], pos=["A01 C 0", "A02 C 1"])

caso("03-excedente-fisico", "Sobran 3 unidades en un registro existente.",
     ["A01 C", "A02 C"],
     ["A01 P001 L01 UN 10", "A02 P002 L02 UN 5"],
     ["A01 P001 L01 UN 13", "A02 P002 L02 UN 5"],
     ind="1/2 1/2 2/2 2/2", uni={"UN": "15/18"},
     reg=["A01 P001 L01 DC", "A02 P002 L02 OK"], pos=["A01 C 0", "A02 C 1"])

caso("04-error-de-ubicacion", "Todo el lote está en una posición que el sistema tiene vacía. El cero de A01 está escrito.",
     ["A01 C", "A02 C"],
     ["A01 P001 L01 UN 10"],
     ["A01 P001 L01 UN 0", "A02 P001 L01 UN 10"],
     ind="0/1 0/2 2/2 1/1", uni={"UN": "0/20"},
     reg=["A01 P001 L01 DC", "A02 P001 L01 HN"], pos=["A01 C 0", "A02 C 0"],
     comp=["entre_posiciones W1|P001|L01|UN 10"])

caso("05-compensadas-entre-posiciones", "El total del lote coincide, pero dos posiciones están mal. Un tercer sobrante hace parcial la compensación de P002.",
     ["A01 C", "A02 C", "A03 C"],
     ["A01 P001 L01 UN 50", "A02 P001 L01 UN 20", "A01 P002 L02 UN 10", "A03 P002 L02 UN 10"],
     ["A01 P001 L01 UN 40", "A02 P001 L01 UN 30", "A01 P002 L02 UN 7", "A03 P002 L02 UN 11"],
     ind="0/4 0/3 3/3 4/4", uni={"UN": "77/101"},
     reg=["A01 P001 L01 DC", "A02 P001 L01 DC", "A01 P002 L02 DC", "A03 P002 L02 DC"],
     pos=["A01 C 0", "A02 C 0", "A03 C 0"],
     comp=["entre_posiciones W1|P001|L01|UN 10", "entre_posiciones W1|P002|L02|UN 1"])

caso("06-sku-en-un-solo-archivo", "P002 está solo en el sistema: no es faltante. P009 está solo en el conteo: baja el ILA y no entra en el IRA.",
     ["A01 C", "A02 C"],
     ["A01 P001 L01 UN 10", "A01 P002 L02 UN 5", "A02 P003 L03 UN 8"],
     ["A01 P001 L01 UN 10", "A02 P003 L03 UN 8", "A02 P009 L09 UN 2"],
     ind="2/2 0/1 1/2 2/3", uni={"UN": "18/20"},
     reg=["A01 P001 L01 OK", "A01 P002 L02 NC", "A02 P003 L03 OK", "A02 P009 L09 HN"],
     pos=["A01 X -", "A02 C 0"])

caso("07-duplicados", "Clave repetida en el sistema (A01) y en el conteo (A02). Ninguna se suma ni se elige.",
     ["A01 C", "A02 C", "A03 C"],
     ["A01 P001 L01 UN 10", "A01 P001 L01 UN 5", "A01 P002 L02 UN 4", "A02 P003 L03 UN 8", "A03 P004 L04 UN 6"],
     ["A01 P001 L01 UN 15", "A01 P002 L02 UN 4", "A02 P003 L03 UN 8", "A02 P003 L03 UN 7", "A03 P004 L04 UN 6"],
     ind="2/2 1/1 3/3 4/4", uni={"UN": "10/10"},
     reg=["A01 P001 L01 QU", "A01 P002 L02 OK", "A02 P003 L03 QU", "A03 P004 L04 OK"],
     pos=["A01 C -", "A02 C -", "A03 C 1"],
     cuar=["sistema 2 clave_duplicada", "sistema 3 clave_duplicada", "conteo 4 clave_duplicada", "conteo 5 clave_duplicada"])

caso("08-cantidades-invalidas", "Cantidad nula, texto, conteo negativo, cuatro decimales y formato SAP con signo al final.",
     ["A01 C", "A02 C", "A03 C", "A04 C", "A05 C", "A06 C"],
     ["A01 P001 L01 UN 10", "A02 P002 L02 UN abc", "A03 P003 L03 UN 8", "A04 P004 L04 KG 1.5", "A05 P005 L05 UN 5-", "A06 P006 L06 KG 2.125"],
     ["A01 P001 L01 UN ~", "A02 P002 L02 UN 5", "A03 P003 L03 UN -8", "A04 P004 L04 KG 1.5001", "A05 P005 L05 UN 5", "A06 P006 L06 KG 2.125"],
     ind="1/1 1/1 6/6 6/6", uni={"KG": "2.125/2.125"},
     reg=["A01 P001 L01 QU", "A02 P002 L02 QU", "A03 P003 L03 QU", "A04 P004 L04 QU", "A05 P005 L05 QU", "A06 P006 L06 OK"],
     pos=["A01 C -", "A02 C -", "A03 C -", "A04 C -", "A05 C -", "A06 C 1"],
     cuar=["conteo 2 cantidad_nula", "sistema 3 cantidad_no_numerica", "conteo 4 conteo_negativo",
           "conteo 5 mas_de_tres_decimales", "sistema 6 cantidad_no_numerica"])

caso("09-sku-en-varias-posiciones", "P001 L01 está en tres posiciones y falta en dos. Dos faltantes no se compensan.",
     ["A01 C", "A02 C", "A03 C"],
     ["A01 P001 L01 UN 10", "A02 P001 L01 UN 20", "A03 P001 L01 UN 30"],
     ["A01 P001 L01 UN 10", "A02 P001 L01 UN 18", "A03 P001 L01 UN 29"],
     ind="1/3 1/3 3/3 3/3", uni={"UN": "57/60"},
     reg=["A01 P001 L01 OK", "A02 P001 L01 DC", "A03 P001 L01 DC"], pos=["A01 C 1", "A02 C 0", "A03 C 0"])

caso("10-tolerancia", "Tolerancia de 1 unidad o 2%. A01 en el límite de 2%, A02 lo supera, A03 en el límite de 1 unidad, A04 contado en cero nunca se tolera.",
     ["A01 C", "A02 C", "A03 C", "A04 C"],
     ["A01 P001 L01 UN 200", "A02 P002 L02 UN 200", "A03 P003 L03 UN 10", "A04 P004 L04 UN 1"],
     ["A01 P001 L01 UN 196", "A02 P002 L02 UN 195", "A03 P003 L03 UN 11", "A04 P004 L04 UN 0"],
     params={"tolerancia_unidades": "1", "tolerancia_porcentaje": "0.02"},
     ind="0/4 0/4 4/4 4/4", tol="2/4 2/4", uni={"UN": "401/412"},
     reg=["A01 P001 L01 OK", "A02 P002 L02 DC", "A03 P003 L03 OK", "A04 P004 L04 DC"],
     pos=["A01 C 1", "A02 C 0", "A03 C 1", "A04 C 0"])

caso("11-ejemplo-jl-posiciones", "Primer ejemplo de JL: IRA 80%, ILA 50%.",
     ["A-01 C", "A-02 C"],
     ["A-01 P001 L01 UN 10", "A-01 P002 L02 UN 10", "A-01 P003 L03 UN 10", "A-02 P004 L04 UN 10", "A-02 P005 L05 UN 10"],
     ["A-01 P001 L01 UN 10", "A-01 P002 L02 UN 10", "A-01 P003 L03 UN 9", "A-02 P004 L04 UN 10", "A-02 P005 L05 UN 10"],
     ind="4/5 1/2 2/2 5/5", uni={"UN": "49/50"},
     reg=["A-01 P001 L01 OK", "A-01 P002 L02 OK", "A-01 P003 L03 DC", "A-02 P004 L04 OK", "A-02 P005 L05 OK"],
     pos=["A-01 C 0", "A-02 C 1"])

caso("12-ejemplo-jl-lotes", "Segundo ejemplo de JL: varios lotes en A01. IRA 75%, ILA 50%.",
     ["A01 C", "B01 C"],
     ["A01 P001 L01 UN 20", "A01 P001 L02 UN 30", "A01 P002 L03 UN 15", "B01 P001 L01 UN 10"],
     ["A01 P001 L01 UN 20", "A01 P001 L02 UN 28", "A01 P002 L03 UN 15", "B01 P001 L01 UN 10"],
     ind="3/4 1/2 2/2 4/4", uni={"UN": "73/75"},
     reg=["A01 P001 L01 OK", "A01 P001 L02 DC", "A01 P002 L03 OK", "B01 P001 L01 OK"], pos=["A01 C 0", "B01 C 1"])

caso("13-ejemplo-del-contrato", "Ejemplo completo del contrato v3.",
     ["A01 C", "A02 C", "B01 C", "B02 C", "C01 P", "C02 X", "C03 P", "D01 C"],
     ["A01 P001 L01 UN 20", "A01 P001 L02 UN 30", "A01 P002 L03 UN 15", "B01 P001 L01 UN 10", "B02 P003 L04 UN -10",
      "C01 P005 L06 UN 25", "C02 P002 L07 UN 12", "C02 P006 L08 UN 8", "C03 P007 L09 UN 5", "D01 P004 L05 UN 40"],
     ["A01 P001 L01 UN 20", "A01 P001 L02 UN 28", "A01 P002 L03 UN 15", "B01 P001 L01 UN 10", "B01 P001 L02 UN 2",
      "B02 P003 L04 UN 0", "C02 P002 L07 UN 12", "D01 P004 L05 UN 40"],
     ind="5/7 2/5 5/8 7/10", uni={"UN": "125/129"},
     reg=["A01 P001 L01 OK", "A01 P001 L02 DC", "A01 P002 L03 OK", "B01 P001 L01 OK", "B01 P001 L02 HN", "B02 P003 L04 SN",
          "C01 P005 L06 NC", "C02 P002 L07 OK", "C02 P006 L08 NC", "C03 P007 L09 NC", "D01 P004 L05 OK"],
     pos=["A01 C 0", "A02 C 1 V", "B01 C 0", "B02 C 0", "C01 P -", "C02 X -", "C03 P -", "D01 C 1"],
     comp=["entre_posiciones W1|P001|L02|UN 2"])

caso("14-avance-de-posiciones", "Parcial con todas las líneas sigue parcial; pendiente con líneas pasa a parcial; el error de A02 no entra en el ILA; A04 vacía confirmada.",
     ["A01 X", "A02 P", "A03 P no", "A04 C"],
     ["A01 P001 L01 UN 10", "A02 P002 L02 UN 10", "A03 P003 L03 UN 10"],
     ["A01 P001 L01 UN 10", "A02 P002 L02 UN 9"],
     ind="1/2 1/1 1/4 2/3", uni={"UN": "19/20"},
     reg=["A01 P001 L01 OK", "A02 P002 L02 DC", "A03 P003 L03 NC"],
     pos=["A01 X -", "A02 X -", "A03 P -", "A04 C 1 V"])

caso("15-varios-sku-y-lotes", "Tres SKU y cuatro lotes en una posición, un producto sin lote y un código con ceros a la izquierda.",
     ["A01 C", "A02 C"],
     ["A01 P001 L01 UN 10", "A01 P001 L02 UN 20", "A01 P002 L01 KG 1.250", "A01 000123 - UN 7", "A02 P001 L01 UN 5"],
     ["A01 P001 L01 UN 12", "A01 P001 L02 UN 18", "A01 P002 L01 KG 1.25", "A01 000123 - UN 7", "A02 P001 L01 UN 5"],
     ind="3/5 1/2 2/2 5/5", uni={"UN": "40/44", "KG": "1.25/1.25"},
     reg=["A01 P001 L01 DC", "A01 P001 L02 DC", "A01 P002 L01 OK", "A01 000123 - OK", "A02 P001 L01 OK"],
     pos=["A01 C 0", "A02 C 1"], comp=["entre_lotes W1|A01|P001|UN 2"])

caso("16-lote-equivocado-con-cero", "El conteo confirma cero en L01 y encuentra L02.",
     ["A01 C"], ["A01 P001 L01 UN 20"], ["A01 P001 L01 UN 0", "A01 P001 L02 UN 20"],
     ind="0/1 0/1 1/1 1/1", uni={"UN": "0/40"},
     reg=["A01 P001 L01 DC", "A01 P001 L02 HN"], pos=["A01 C 0"], comp=["entre_lotes W1|A01|P001|UN 20"])

caso("17-lote-equivocado-sin-cero", "Precisión 2 de JL: se encuentra L02 y nadie confirmó cero en L01. L01 queda no contado, nunca en cero.",
     ["A01 C"], ["A01 P001 L01 UN 20"], ["A01 P001 L02 UN 20"],
     ind="0/0 0/0 0/1 0/1", uni={"UN": "0/20"},
     reg=["A01 P001 L01 NC", "A01 P001 L02 HN"], pos=["A01 X -"])

caso("18-unidad-de-medida-distinta", "10 CJ no se comparan con 10 UN. Sale de la exactitud por unidades y de las compensaciones.",
     ["A01 C", "A02 C"],
     ["A01 P001 L01 UN 10", "A02 P001 L01 UN 6"],
     ["A01 P001 L01 CJ 10", "A02 P001 L01 UN 8"],
     ind="0/2 0/2 2/2 2/2", uni={"UN": "6/8"},
     reg=["A01 P001 L01 AI", "A02 P001 L01 DC"], pos=["A01 C 0", "A02 C 0"])

caso("19-fecha-fuera-del-corte", "A02 se contó al día siguiente. Suma al cumplimiento, no a IRA ni ILA.",
     ["A01 C", "A02 C"],
     ["A01 P001 L01 UN 10", "A02 P002 L02 UN 10"],
     ["A01 P001 L01 UN 10", "A02 P002 L02 UN 4 2026-12-31"],
     ind="1/1 1/1 2/2 2/2", uni={"UN": "10/10"},
     reg=["A01 P001 L01 OK", "A02 P002 L02 NX"], pos=["A01 C 1", "A02 C -"])

caso("20-movimientos-no-descartados", "A02 tuvo movimientos y A03 no tiene confirmación. Sus diferencias no se atribuyen al registro.",
     ["A01 C", "A02 C no", "A03 C ~"],
     ["A01 P001 L01 UN 10", "A02 P001 L01 UN 10", "A03 P002 L02 UN 5"],
     ["A01 P001 L01 UN 12", "A02 P001 L01 UN 8", "A03 P002 L02 UN 5"],
     ind="0/1 0/1 3/3 3/3", uni={"UN": "10/12"},
     reg=["A01 P001 L01 DC", "A02 P001 L01 NX", "A03 P002 L02 NX"], pos=["A01 C 0", "A02 C -", "A03 C -"])

caso("21-saldo-negativo", "Ejemplo del hallazgo IAM-04: A01 no contiene un sobrante físico, así que no hay compensación.",
     ["A01 C", "B01 C"],
     ["A01 P001 L01 UN -10", "B01 P001 L01 UN 20"],
     ["A01 P001 L01 UN 0", "B01 P001 L01 UN 10"],
     ind="0/2 0/2 2/2 2/2", uni={"UN": "10/20"},
     reg=["A01 P001 L01 SN", "B01 P001 L01 DC"], pos=["A01 C 0", "B01 C 0"])

caso("22-conteo-fuera-del-plan", "Z99 no está en el plan. Se informa y no compensa el faltante de A01.",
     ["A01 C"],
     ["A01 P001 L01 UN 10", "Z98 P002 L02 UN 7"],
     ["A01 P001 L01 UN 8", "Z99 P001 L01 UN 2"],
     ind="0/1 0/1 1/1 1/1", uni={"UN": "8/10"},
     reg=["A01 P001 L01 DC"], pos=["A01 C 0"], fuera=["Z99 P001 L01"])

caso("23-completa-con-registro-ausente", "La posición se declaró completa, pero falta la línea de P002. Pasa a parcial. El sobrante de A02 no se compensa con un faltante supuesto.",
     ["A01 C", "A02 C"],
     ["A01 P001 L01 UN 10", "A01 P002 L02 UN 5", "A02 P002 L02 UN 5"],
     ["A01 P001 L01 UN 10", "A02 P002 L02 UN 10"],
     ind="1/2 0/1 1/2 2/3", uni={"UN": "15/20"},
     reg=["A01 P001 L01 OK", "A01 P002 L02 NC", "A02 P002 L02 DC"], pos=["A01 X -", "A02 C 0"])

caso("24-lote-omitido", "El conteo no indica el lote y el sistema solo tiene P001 con lote. La línea va a cuarentena y L01 queda no contado.",
     ["A01 C", "A02 C"],
     ["A01 P001 L01 UN 10", "A02 P002 L02 UN 5"],
     ["A01 P001 - UN 10", "A02 P002 L02 UN 5"],
     ind="1/1 1/1 1/2 1/2", uni={"UN": "5/5"},
     reg=["A01 P001 L01 NC", "A01 P001 - QU", "A02 P002 L02 OK"], pos=["A01 X -", "A02 C 1"],
     cuar=["conteo 2 lote_omitido"])

caso("25-hu-en-la-clave", "Dos unidades de almacén del mismo lote en una posición. Con HU activada son dos registros, no un duplicado.",
     ["A01 C"],
     ["A01 P001 L01 UN 10 @HU1", "A01 P001 L01 UN 10 @HU2"],
     ["A01 P001 L01 UN 10 @HU1", "A01 P001 L01 UN 9 @HU2"],
     opciones={"use_handling_unit": "si"},
     ind="1/2 0/1 1/1 2/2", uni={"UN": "19/20"},
     reg=["A01 P001 L01|HU1 OK", "A01 P001 L01|HU2 DC"], pos=["A01 C 0"])

caso("26-saldo-sistemico-cero", "Precisión 1 de JL: los saldos cero sin existencias no entran en ningún denominador ni exigen línea de conteo.",
     ["A01 C", "A02 C", "A03 C", "A04 P"],
     ["A01 P001 L01 UN 10", "A01 P002 L02 UN 0", "A01 P003 L03 UN 0", "A02 P004 L04 UN 0", "A03 P005 L05 UN 0", "A04 P006 L06 UN 0"],
     ["A01 P001 L01 UN 10", "A01 P003 L03 UN 0", "A03 P005 L05 UN 4"],
     ind="1/2 2/3 3/4 2/2", uni={"UN": "10/14"},
     reg=["A01 P001 L01 OK", "A01 P002 L02 VA", "A01 P003 L03 VA", "A02 P004 L04 VA", "A03 P005 L05 DC", "A04 P006 L06 VA"],
     pos=["A01 C 1", "A02 C 1 V", "A03 C 0", "A04 P -"])

caso("27-vencimiento", "Con vencimiento activado: A02 difiere, A03 no lo informa y A04 contado en cero no lo exige.",
     ["A01 C", "A02 C", "A03 C", "A04 C"],
     ["A01 P001 L01 UN 10 #2027-06-30", "A02 P002 L02 UN 10 #2027-06-30", "A03 P003 L03 UN 10 #2027-06-30", "A04 P004 L04 UN 10 #2027-06-30"],
     ["A01 P001 L01 UN 10 #2027-06-30", "A02 P002 L02 UN 10 #2027-07-31", "A03 P003 L03 UN 10 #", "A04 P004 L04 UN 0 #"],
     opciones={"verify_expiry": "si"},
     ind="1/3 1/3 4/4 4/4", uni={"UN": "20/30"},
     reg=["A01 P001 L01 OK", "A02 P002 L02 AI", "A03 P003 L03 QU", "A04 P004 L04 DC"],
     pos=["A01 C 1", "A02 C 0", "A03 C -", "A04 C 0"], cuar=["conteo 4 atributo_ausente"])

caso("28-prioridad-y-valor", "Con costos, el orden es por valor: 70, 20, 8 y 2. Los costos son simulados.",
     ["A01 C", "A02 C", "A03 C", "A04 C"],
     ["A01 P001 L01 UN 10 $7", "A02 P002 L02 UN 40 $1", "A03 P003 L03 UN 10 $8", "A04 P004 L04 UN 5 $2"],
     ["A01 P001 L01 UN 0", "A02 P002 L02 UN 20", "A03 P003 L03 UN 9", "A04 P004 L04 UN 6"],
     ind="0/4 0/4 4/4 4/4", uni={"UN": "34/66"}, valor="102/202",
     reg=["A01 P001 L01 DC", "A02 P002 L02 DC", "A03 P003 L03 DC", "A04 P004 L04 DC"],
     pos=["A01 C 0", "A02 C 0", "A03 C 0", "A04 C 0"],
     prio=["A01 P001 L01 alta", "A02 P002 L02 alta", "A03 P003 L03 media", "A04 P004 L04 baja"])

caso("29-formato-excel-es", "Punto y coma, coma decimal y Windows-1252, con una ubicación acentuada.",
     ["Ñ01 C"], ["Ñ01 P001 L01 KG 1,500"], ["Ñ01 P001 L01 KG 1,25"], formato="excel",
     ind="0/1 0/1 1/1 1/1", uni={"KG": "1.25/1.5"}, reg=["Ñ01 P001 L01 DC"], pos=["Ñ01 C 0"])

caso("30-rechazo-falta-columna", "El conteo no trae la columna uom. Se rechaza completo.",
     ["A01 C"], ["A01 P001 L01 UN 10"], ["A01 P001 L01 UN 10"], quitar=("conteo", "uom"), rechazo=["conteo", "uom"])

caso("31-rechazo-atributo-sin-columna", "El plan activa HU y el sistema no trae la columna.",
     ["A01 C"], ["A01 P001 L01 UN 10"], ["A01 P001 L01 UN 10 @HU1"],
     opciones={"use_handling_unit": "si"}, rechazo=["sistema", "handling_unit"])

caso("32-compensacion-provisional", "Faltan 2 y sobran 2 del mismo lote, pero C01 sigue pendiente con ese SKU: la señal es provisional.",
     ["A01 C", "B01 C", "C01 P"],
     ["A01 P001 L01 UN 10", "B01 P001 L01 UN 10", "C01 P001 L01 UN 10"],
     ["A01 P001 L01 UN 8", "B01 P001 L01 UN 12"],
     ind="0/2 0/2 2/3 2/3", uni={"UN": "18/22"},
     reg=["A01 P001 L01 DC", "B01 P001 L01 DC", "C01 P001 L01 NC"], pos=["A01 C 0", "B01 C 0", "C01 P -"],
     comp=["entre_posiciones W1|P001|L01|UN 2 provisional"])

caso("33-prioridad-sin-costo", "Falta un costo: se ordena por cantidad dentro de cada unidad de medida y no hay exactitud por valor.",
     ["A01 C", "A02 C", "A03 C"],
     ["A01 P001 L01 UN 10 $7", "A02 P002 L02 UN 10 $", "A03 P003 L03 KG 5 $4"],
     ["A01 P001 L01 UN 8", "A02 P002 L02 UN 2", "A03 P003 L03 KG 2"],
     ind="0/3 0/3 3/3 3/3", uni={"UN": "10/20", "KG": "2/5"},
     reg=["A01 P001 L01 DC", "A02 P002 L02 DC", "A03 P003 L03 DC"], pos=["A01 C 0", "A02 C 0", "A03 C 0"],
     prio=["A03 P003 L03 alta", "A02 P002 L02 alta", "A01 P001 L01 media"])

caso("34-costo-de-un-hallazgo", "El hallazgo toma el costo que el sistema da a ese SKU: 4 x 5 = 20 y 3 x 5 = 15. Los costos son simulados.",
     ["A01 C", "A02 C"],
     ["A01 P001 L01 UN 10 $5"],
     ["A01 P001 L01 UN 6", "A02 P001 L02 UN 3"],
     ind="0/1 0/2 2/2 1/1", uni={"UN": "6/13"}, valor="30/65",
     reg=["A01 P001 L01 DC", "A02 P001 L02 HN"], pos=["A01 C 0", "A02 C 0"],
     prio=["A01 P001 L01 alta", "A02 P001 L02 alta"])

# Casos 35 a 47: hallazgos AUD-01 a AUD-04 de la auditoría externa.

caso("35-compensacion-entre-posiciones-con-hu", "AUD-01. A01 cruza 100 unidades entre sus propias HU: eso no es un error de ubicación. Con B01 solo se puede compensar 1.",
     ["A01 C", "B01 C"],
     ["A01 P001 L01 UN 100 @HU1", "A01 P001 L01 UN 1 @HU2", "B01 P001 L01 UN 1 @HU3"],
     ["A01 P001 L01 UN 0 @HU1", "A01 P001 L01 UN 101 @HU2", "B01 P001 L01 UN 0 @HU3"],
     opciones={"use_handling_unit": "si"},
     ind="0/3 0/2 2/2 3/3", uni={"UN": "1/202"},
     reg=["A01 P001 L01|HU1 DC", "A01 P001 L01|HU2 DC", "B01 P001 L01|HU3 DC"], pos=["A01 C 0", "B01 C 0"],
     comp=["entre_posiciones W1|P001|L01|UN 1"])

caso("36-compensacion-entre-lotes-con-hu", "AUD-01. El mismo problema entre lotes: el cruce entre HU de L01 no cuenta y con L02 solo se puede compensar 1.",
     ["A01 C"],
     ["A01 P001 L01 UN 100 @HU1", "A01 P001 L01 UN 1 @HU2", "A01 P001 L02 UN 1 @HU3"],
     ["A01 P001 L01 UN 0 @HU1", "A01 P001 L01 UN 101 @HU2", "A01 P001 L02 UN 0 @HU3"],
     opciones={"use_handling_unit": "si"},
     ind="0/3 0/1 1/1 3/3", uni={"UN": "1/202"},
     reg=["A01 P001 L01|HU1 DC", "A01 P001 L01|HU2 DC", "A01 P001 L02|HU3 DC"], pos=["A01 C 0"],
     comp=["entre_lotes W1|A01|P001|UN 1"])

caso("37-compensacion-con-estado-de-stock", "AUD-01. A01 tiene -4 y +4, B01 tiene -2 y +1. Entre posiciones: 2 de A01 hacia B01 y 1 de B01 hacia A01, en total 3.",
     ["A01 C", "B01 C"],
     ["A01 P001 L01 UN 10 %LIBRE", "A01 P001 L01 UN 5 %BLOQ", "B01 P001 L01 UN 10 %LIBRE", "B01 P001 L01 UN 1 %BLOQ"],
     ["A01 P001 L01 UN 6 %LIBRE", "A01 P001 L01 UN 9 %BLOQ", "B01 P001 L01 UN 8 %LIBRE", "B01 P001 L01 UN 2 %BLOQ"],
     opciones={"use_stock_status": "si"},
     ind="0/4 0/2 2/2 4/4", uni={"UN": "20/31"},
     reg=["A01 P001 L01|LIBRE DC", "A01 P001 L01|BLOQ DC", "B01 P001 L01|LIBRE DC", "B01 P001 L01|BLOQ DC"], pos=["A01 C 0", "B01 C 0"],
     comp=["entre_posiciones W1|P001|L01|UN 3"])

caso("38-costos-equivalentes", "AUD-02. 5 y 5.00 son el mismo costo, así que el hallazgo de P001 lo toma.",
     ["A01 C", "A02 C", "A03 C"],
     ["A01 P001 L01 UN 10 $5", "A02 P001 L02 UN 4 $5.00"],
     ["A01 P001 L01 UN 6", "A02 P001 L02 UN 4", "A03 P001 L03 UN 3"],
     ind="1/2 1/3 3/3 2/2", uni={"UN": "10/17"}, valor="50/85",
     reg=["A01 P001 L01 DC", "A02 P001 L02 OK", "A03 P001 L03 HN"], pos=["A01 C 0", "A02 C 1", "A03 C 0"],
     prio=["A01 P001 L01 alta", "A03 P001 L03 alta"])

caso("39-costos-invalidos", "AUD-02. Un costo no numérico y uno negativo se informan y dejan el valor en N/D. Los demás indicadores no cambian y la prioridad es por cantidad.",
     ["A01 C", "A02 C", "A03 C", "A04 C"],
     ["A01 P001 L01 UN 10 $abc", "A02 P002 L02 UN 10 $4", "A03 P003 L03 UN 5 $-3", "A04 P004 L04 UN 10 $1"],
     ["A01 P001 L01 UN 10", "A02 P002 L02 UN 8", "A03 P003 L03 UN 5", "A04 P004 L04 UN 5"],
     ind="2/4 2/4 4/4 4/4", uni={"UN": "28/35"}, malcosto=[2, 4],
     reg=["A01 P001 L01 OK", "A02 P002 L02 DC", "A03 P003 L03 OK", "A04 P004 L04 DC"],
     pos=["A01 C 1", "A02 C 0", "A03 C 1", "A04 C 0"],
     prio=["A04 P004 L04 alta", "A02 P002 L02 alta"])

caso("40-costo-ambiguo", "AUD-02. El sistema da dos costos distintos a P001: el del hallazgo no se puede determinar y el valor queda en N/D.",
     ["A01 C", "A02 C", "A03 C"],
     ["A01 P001 L01 UN 10 $5", "A02 P001 L02 UN 10 $6"],
     ["A01 P001 L01 UN 10", "A02 P001 L02 UN 10", "A03 P001 L03 UN 2"],
     ind="2/2 2/3 3/3 2/2", uni={"UN": "20/22"},
     reg=["A01 P001 L01 OK", "A02 P001 L02 OK", "A03 P001 L03 HN"], pos=["A01 C 1", "A02 C 1", "A03 C 0"],
     prio=["A03 P001 L03 alta"])

caso("41-costo-de-otro-almacen", "AUD-02. P001 solo tiene costo en el almacén W2. No se usa para un hallazgo en W1 y el valor queda en N/D.",
     ["A01 C", "W2:A01 C"],
     ["A01 P002 L02 UN 10 $2", "W2:A01 P001 L01 UN 10 $5"],
     ["A01 P002 L02 UN 10", "A01 P001 L01 UN 3", "W2:A01 P001 L01 UN 10"],
     ind="2/2 1/2 2/2 2/2", uni={"UN": "20/23"},
     reg=["A01 P002 L02 OK", "A01 P001 L01 HN", "W2:A01 P001 L01 OK"], pos=["A01 C 0", "W2:A01 C 1"],
     prio=["A01 P001 L01 alta"])

caso("42-costo-con-coma-decimal", "AUD-02. Con punto y coma, el costo admite coma decimal, igual que la cantidad.",
     ["A01 C"], ["A01 P001 L01 UN 10 $2,50"], ["A01 P001 L01 UN 8"], formato="excel",
     ind="0/1 0/1 1/1 1/1", uni={"UN": "8/10"}, valor="20/25",
     reg=["A01 P001 L01 DC"], pos=["A01 C 0"], prio=["A01 P001 L01 alta"])

caso("43-vencimiento-ausente-en-sistema", "AUD-03. A01 va a cuarentena. No se exige vencimiento si se contó cero (A02), si falta contar (A03) o si el saldo es cero (A04).",
     ["A01 C", "A02 C", "A03 P", "A04 C", "A05 C"],
     ["A01 P001 L01 UN 10 #", "A02 P002 L02 UN 10 #", "A03 P003 L03 UN 10 #", "A04 P004 L04 UN 0 #", "A05 P005 L05 UN 10 #2027-06-30"],
     ["A01 P001 L01 UN 10 #2027-06-30", "A02 P002 L02 UN 0 #", "A04 P004 L04 UN 4 #2027-06-30", "A05 P005 L05 UN 10 #2027-06-30"],
     opciones={"verify_expiry": "si"},
     ind="1/3 1/3 4/5 4/5", uni={"UN": "10/24"},
     reg=["A01 P001 L01 QU", "A02 P002 L02 DC", "A03 P003 L03 NC", "A04 P004 L04 DC", "A05 P005 L05 OK"],
     pos=["A01 C -", "A02 C 0", "A03 P -", "A04 C 0", "A05 C 1"], cuar=["sistema 2 atributo_ausente"])

caso("44-rechazo-posicion-duplicada", "AUD-04. A01 aparece dos veces en el plan, como completa y como pendiente. Se rechaza completo.",
     ["A01 C", "A01 P"], ["A01 P001 L01 UN 10"], ["A01 P001 L01 UN 10"], rechazo=["plan", "location"])

caso("45-rechazo-dos-fechas-de-corte", "AUD-04. El plan tiene dos fechas de corte.",
     ["A01 C", "A02 C si cutoff_date=2026-12-29"], ["A01 P001 L01 UN 10"], ["A01 P001 L01 UN 10"], rechazo=["plan", "cutoff_date"])

caso("46-rechazo-dos-planes", "AUD-04. El archivo mezcla dos planes.",
     ["A01 C", "A02 C si plan_id=OTRO"], ["A01 P001 L01 UN 10"], ["A01 P001 L01 UN 10"], rechazo=["plan", "plan_id"])

caso("47-rechazo-opcion-contradictoria", "AUD-04. Una fila del plan activa el vencimiento y otra no.",
     ["A01 C", "A02 C si verify_expiry=no"], ["A01 P001 L01 UN 10 #2027-06-30"], ["A01 P001 L01 UN 10 #2027-06-30"],
     opciones={"verify_expiry": "si"}, rechazo=["plan", "verify_expiry"])

# Casos 48 y 49: vigencia del costo, segunda auditoría externa.

caso("48-costo-anterior-al-corte", "El único costo de P001 es de un registro anterior al corte. No se usa para el hallazgo y el valor queda en N/D.",
     ["A01 C", "A02 C", "A03 C"],
     ["A01 P001 L01 UN 10 $5 2026-12-29", "A02 P002 L02 UN 10 $2"],
     ["A01 P001 L01 UN 10", "A02 P002 L02 UN 10", "A03 P001 L03 UN 3"],
     ind="1/1 1/2 3/3 2/2", uni={"UN": "10/13"},
     reg=["A01 P001 L01 NX", "A02 P002 L02 OK", "A03 P001 L03 HN"], pos=["A01 C -", "A02 C 1", "A03 C 0"],
     prio=["A03 P001 L03 alta"])

caso("49-costo-vigente-y-anterior", "P001 tiene costo 6 antes del corte y 5 en el corte. El anterior se ignora: el hallazgo usa 5, sin ambigüedad.",
     ["A01 C", "A02 C", "A03 C"],
     ["A01 P001 L01 UN 10 $6 2026-12-29", "A02 P001 L02 UN 10 $5"],
     ["A01 P001 L01 UN 10", "A02 P001 L02 UN 10", "A03 P001 L03 UN 3"],
     ind="1/1 1/2 3/3 2/2", uni={"UN": "10/13"}, valor="50/65",
     reg=["A01 P001 L01 NX", "A02 P001 L02 OK", "A03 P001 L03 HN"], pos=["A01 C -", "A02 C 1", "A03 C 0"],
     prio=["A03 P001 L03 alta"])

# Casos 50 a 54: hallazgos MOT-01 a MOT-03 de la auditoría del motor, su extensión a costos y la lectura de 1.234.

caso("50-sistema-sin-ubicacion", "MOT-01. Una fila del sistema sin ubicación y otra sin almacén van a cuarentena. No pertenecen a ninguna posición, así que no alteran los indicadores.",
     ["A01 C"],
     ["A01 P001 L01 UN 10", "? P002 L02 UN 7", "?:A01 P003 L03 UN 4"],
     ["A01 P001 L01 UN 10"],
     ind="1/1 1/1 1/1 1/1", uni={"UN": "10/10"},
     reg=["A01 P001 L01 OK"], pos=["A01 C 1"], cuar=["sistema 3 atributo_ausente", "sistema 4 atributo_ausente"])

caso("51-dos-motivos-en-una-linea", "MOT-02. A la línea contada le faltan el lote y el vencimiento: se informan los dos motivos.",
     ["A01 C", "A02 C"],
     ["A01 P001 L01 UN 10 #2027-06-30", "A02 P002 L02 UN 5 #2027-06-30"],
     ["A01 P001 - UN 10 #", "A02 P002 L02 UN 5 #2027-06-30"],
     opciones={"verify_expiry": "si"},
     ind="1/1 1/1 1/2 1/2", uni={"UN": "5/5"},
     reg=["A01 P001 L01 NC", "A01 P001 - QU", "A02 P002 L02 OK"], pos=["A01 X -", "A02 C 1"],
     cuar=["conteo 2 atributo_ausente", "conteo 2 lote_omitido"])

caso("52-filas-vacias", "MOT-03. Las filas vacías se ignoran en los tres archivos y no cambian la numeración: la cantidad inválida está en la fila 4.",
     ["A01 C", "VACIA", "A02 C", "VACIA"],
     ["A01 P001 L01 UN 10", "VACIA", "A02 P002 L02 UN 5", "VACIA"],
     ["A01 P001 L01 UN 10", "VACIA", "A02 P002 L02 UN abc", "VACIA"], formato="excel",
     ind="1/1 1/1 2/2 2/2", uni={"UN": "10/10"},
     reg=["A01 P001 L01 OK", "A02 P002 L02 QU"], pos=["A01 C 1", "A02 C -"], cuar=["conteo 4 cantidad_no_numerica"])

caso("53-costo-de-fila-sin-ubicacion", "Extensión de MOT-01. El único costo de P001 está en una fila sin ubicación: no se usa para el hallazgo y el valor queda en N/D.",
     ["A01 C"],
     ["A01 P002 L02 UN 10 $2", "? P001 L01 UN 4 $5"],
     ["A01 P002 L02 UN 10", "A01 P001 L03 UN 3"],
     ind="1/1 0/1 1/1 1/1", uni={"UN": "10/13"},
     reg=["A01 P002 L02 OK", "A01 P001 L03 HN"], pos=["A01 C 0"], cuar=["sistema 3 atributo_ausente"],
     prio=["A01 P001 L03 alta"])

caso("54-punto-decimal-con-punto-y-coma", "Decisión de JL: 1.234 es un decimal válido, igual a 1,234 y nunca mil doscientos treinta y cuatro.",
     ["A01 C", "A02 C"],
     ["A01 P001 L01 KG 1.234", "A02 P002 L02 UN 1.234"],
     ["A01 P001 L01 KG 1,234", "A02 P002 L02 UN 1234"], formato="excel",
     ind="1/2 1/2 2/2 2/2", uni={"KG": "1.234/1.234", "UN": "1.234/1234"},
     reg=["A01 P001 L01 OK", "A02 P002 L02 DC"], pos=["A01 C 1", "A02 C 0"])

caso("55-empate-entre-almacenes", "BEN-01. Dos empates entre almacenes, por valor 5 y 2, que cruzan el 80% y el 95% de 50. Decide la posición, no el almacén. Los costos son simulados.",
     ["A01 C", "B01 C", "B02 C", "W2:A02 C", "W2:A03 C"],
     ["A01 P001 L01 UN 20 $2", "B01 P002 L02 UN 10 $1", "B02 P003 L03 UN 6 $1", "W2:A02 P004 L04 UN 3 $5", "W2:A03 P005 L05 UN 4 $2"],
     ["A01 P001 L01 UN 2", "B01 P002 L02 UN 5", "B02 P003 L03 UN 4", "W2:A02 P004 L04 UN 2", "W2:A03 P005 L05 UN 3"],
     ind="0/5 0/5 5/5 5/5", uni={"UN": "16/43"}, valor="29/79",
     reg=["A01 P001 L01 DC", "B01 P002 L02 DC", "B02 P003 L03 DC", "W2:A02 P004 L04 DC", "W2:A03 P005 L05 DC"],
     pos=["A01 C 0", "B01 C 0", "B02 C 0", "W2:A02 C 0", "W2:A03 C 0"],
     prio=["A01 P001 L01 alta", "W2:A02 P004 L04 alta", "B01 P002 L02 media", "W2:A03 P005 L05 media", "B02 P003 L03 baja"])

caso("56-orden-completo-del-desempate", "BEN-01. Seis faltantes iguales, sin costo. Cada par consecutivo se decide por un criterio: posición, SKU, lote, almacén y HU.",
     ["B01 C", "W2:A01 C", "W2:B01 C"],
     ["W2:B01 P002 L02 UN 2 @HU3", "W2:B01 P002 L02 UN 2 @HU1", "B01 P002 L02 UN 2 @HU2",
      "W2:B01 P002 L01 UN 2 @HU2", "W2:B01 P001 L02 UN 2 @HU2", "W2:A01 P002 L02 UN 2 @HU2"],
     ["W2:B01 P002 L02 UN 1 @HU3", "W2:B01 P002 L02 UN 1 @HU1", "B01 P002 L02 UN 1 @HU2",
      "W2:B01 P002 L01 UN 1 @HU2", "W2:B01 P001 L02 UN 1 @HU2", "W2:A01 P002 L02 UN 1 @HU2"],
     opciones={"use_handling_unit": "si"},
     ind="0/6 0/3 3/3 6/6", uni={"UN": "6/12"},
     reg=["W2:A01 P002 L02|HU2 DC", "W2:B01 P001 L02|HU2 DC", "W2:B01 P002 L01|HU2 DC",
          "B01 P002 L02|HU2 DC", "W2:B01 P002 L02|HU1 DC", "W2:B01 P002 L02|HU3 DC"],
     pos=["B01 C 0", "W2:A01 C 0", "W2:B01 C 0"],
     prio=["W2:A01 P002 L02|HU2 alta", "W2:B01 P001 L02|HU2 alta", "W2:B01 P002 L01|HU2 alta",
           "B01 P002 L02|HU2 alta", "W2:B01 P002 L02|HU1 alta", "W2:B01 P002 L02|HU3 media"])


# Casos de la v3.2, del 57 en adelante. Notación adicional:
#   sistema: lot=si|no exp=si|no        conteo: c=inventarista t=equipo      "lot=" deja el valor vacío
#   dif:   por unidad, "sobrantes faltantes neta absoluta"
#   val:   igual, en valor; "-" = N/D                 cob: cobertura "sobrantes faltantes neta-y-absoluta"
#   cuar:  "archivo fila motivo columna"; columna "-" = afecta a la clave completa
#   inv:   por columna, "código contados posiciones evaluados correctos correctos-estricto"; código "-" = sin identificar
#   atr:   "posición sku lote exige-lote exige-vencimiento"   S = si, N = no, D = sin declarar, X = en conflicto
#          si no se indica, todos los registros quedan sin declarar
#   nodet: "posición sku lote atributos"               ign: "archivo fila" con lote ignorado
#   En reg, atr y nodet, un lote vacío con HU se escribe "|HU1"

CERO = "0 0 0 0"
ND = "- - - -"
V = "2027-06-30"

caso("57-atributos-mixtos", "M-01. Productos con y sin lote, y con y sin vencimiento, en un plan que no activa el vencimiento.",
     ["A01 C", "A02 C"],
     [f"A01 P001 L01 UN 10 #{V} lot=si exp=si", f"A01 P002 L02 UN 5 #{V} lot=si exp=si", "A02 P003 - UN 8 lot=no exp=no", "A02 P004 L04 UN 6 lot=si exp=no"],
     [f"A01 P001 L01 UN 10 #{V}", "A01 P002 L02 UN 5 #2027-05-31", "A02 P003 - UN 8", "A02 P004 L04 UN 4"],
     ind="2/4 0/2 2/2 4/4", uni={"UN": "27/29"}, dif={"UN": "0 -2 -2 2"}, val="0 - - -", cob="0/0 0/1 0/1",
     reg=["A01 P001 L01 OK", "A01 P002 L02 AI", "A02 P003 - OK", "A02 P004 L04 DC"], pos=["A01 C 0", "A02 C 0"],
     atr=["A01 P001 L01 S S", "A01 P002 L02 S S", "A02 P003 - N N", "A02 P004 L04 S N"])

caso("58-precedencia-con-plan-activado", "M-01. El plan activa el vencimiento. El SKU con «no» prevalece; el SKU vacío sigue al plan.",
     ["A01 C", "A02 C", "A03 C"],
     [f"A01 P001 L01 UN 10 #{V} exp=si", f"A02 P002 L02 UN 10 #{V} exp=no", f"A03 P003 L03 UN 10 #{V} exp="],
     ["A01 P001 L01 UN 10 #2027-05-31", "A02 P002 L02 UN 10 #2027-05-31", "A03 P003 L03 UN 10 #2027-05-31"],
     opciones={"verify_expiry": "si"},
     ind="1/3 1/3 3/3 3/3", uni={"UN": "30/30"}, dif={"UN": CERO}, val=CERO, cob="0/0 0/0 0/0",
     reg=["A01 P001 L01 AI", "A02 P002 L02 OK", "A03 P003 L03 AI"], pos=["A01 C 0", "A02 C 1", "A03 C 0"],
     atr=["A01 P001 L01 D S", "A02 P002 L02 D N", "A03 P003 L03 D S"])

caso("59-precedencia-con-plan-no", "M-01. El plan dice «no». El SKU con «si» prevalece; el SKU vacío no se verifica.",
     ["A01 C", "A02 C", "A03 C"],
     [f"A01 P001 L01 UN 10 #{V} exp=si", f"A02 P002 L02 UN 10 #{V} exp=no", f"A03 P003 L03 UN 10 #{V} exp="],
     ["A01 P001 L01 UN 10 #2027-05-31", "A02 P002 L02 UN 10 #2027-05-31", "A03 P003 L03 UN 10 #2027-05-31"],
     opciones={"verify_expiry": "no"},
     ind="2/3 2/3 3/3 3/3", uni={"UN": "30/30"}, dif={"UN": CERO}, val=CERO, cob="0/0 0/0 0/0",
     reg=["A01 P001 L01 AI", "A02 P002 L02 OK", "A03 P003 L03 OK"], pos=["A01 C 0", "A02 C 1", "A03 C 1"],
     atr=["A01 P001 L01 D S", "A02 P002 L02 D N", "A03 P003 L03 D N"])

caso("60-lote-ausente-en-sistema", "M-01. El SKU exige lote y el sistema no lo trae. Las 50 unidades contadas no son un sobrante.",
     ["A01 C", "A02 C"],
     ["A01 P001 - UN 50 $2 lot=si", "A02 P002 L02 UN 5 $3 lot=si"],
     ["A01 P001 L01 UN 50", "A02 P002 L02 UN 5"],
     ind="1/1 1/1 1/2 1/2", uni={"UN": "5/5"}, valor="15/15", dif={"UN": CERO}, val=CERO, cob="0/0 0/0 0/0",
     reg=["A01 P001 - QU", "A01 P001 L01 QU", "A02 P002 L02 OK"], pos=["A01 X -", "A02 C 1"],
     cuar=["sistema 2 atributo_ausente lot", "conteo 2 lote_ausente_en_sistema lot"],
     atr=["A01 P001 - S D", "A01 P001 L01 S D", "A02 P002 L02 S D"])

caso("61-lote-ausente-en-conteo", "M-01. El SKU exige lote y el conteo no lo trae: con lote conocido en la posición (A01) y sin registro en ella (A02).",
     ["A01 C", "A02 C"],
     ["A01 P001 L01 UN 10 lot=si", "A02 P002 L02 UN 5 lot=si"],
     ["A01 P001 - UN 10", "A02 P002 L02 UN 5", "A02 P001 - UN 3"],
     ind="1/1 0/0 1/2 1/2", uni={"UN": "5/5"}, dif={"UN": CERO}, val=CERO, cob="0/0 0/0 0/0",
     reg=["A01 P001 L01 NC", "A01 P001 - QU", "A02 P002 L02 OK", "A02 P001 - QU"], pos=["A01 X -", "A02 C -"],
     cuar=["conteo 2 lote_omitido lot", "conteo 4 atributo_ausente lot"],
     atr=["A01 P001 L01 S D", "A01 P001 - S D", "A02 P002 L02 S D", "A02 P001 - S D"])

caso("62-lote-ignorado", "M-01. El SKU no exige lote, pero viene informado en el conteo (A01) o en el sistema (A02). Se normaliza a vacío.",
     ["A01 C", "A02 C"],
     ["A01 P001 - UN 50 lot=no", "A02 P002 L77 UN 8 lot=no"],
     ["A01 P001 L01 UN 50", "A02 P002 - UN 6"],
     ind="1/2 1/2 2/2 2/2", uni={"UN": "56/58"}, dif={"UN": "0 -2 -2 2"}, val="0 - - -", cob="0/0 0/1 0/1",
     reg=["A01 P001 - OK", "A02 P002 - DC"], pos=["A01 C 1", "A02 C 0"], ign=["sistema 3", "conteo 2"],
     atr=["A01 P001 - N D", "A02 P002 - N D"])

caso("63-lotes-que-se-vuelven-duplicados", "M-01. Sin el lote, dos filas comparten clave: en el sistema (A01) y en el conteo (A02). No se suman.",
     ["A01 C", "A02 C"],
     ["A01 P001 L01 UN 10 lot=no", "A01 P001 L02 UN 5 lot=no", "A02 P002 - UN 4 lot=no"],
     ["A01 P001 - UN 15", "A02 P002 L01 UN 2", "A02 P002 L02 UN 2"],
     ind="0/0 0/0 2/2 2/2", uni={}, dif={}, val=ND, cob="0/0 0/0 0/0",
     reg=["A01 P001 - QU", "A02 P002 - QU"], pos=["A01 C -", "A02 C -"],
     cuar=["sistema 2 clave_duplicada -", "sistema 3 clave_duplicada -", "conteo 3 clave_duplicada -", "conteo 4 clave_duplicada -"],
     ign=["sistema 2", "sistema 3", "conteo 3", "conteo 4"], atr=["A01 P001 - N D", "A02 P002 - N D"])

caso("64-configuracion-contradictoria", "M-01. P001 dice «si» en el plan y «no» fuera de él. Su registro vacío en A02 no va a cuarentena.",
     ["A01 C", "A02 C"],
     ["A01 P001 L01 UN 10 lot=si", "B09 P001 L01 UN 3 lot=no", "A02 P002 L02 UN 5 lot=si", "A02 P001 L03 UN 0 lot="],
     ["A01 P001 L01 UN 10", "A02 P002 L02 UN 5"],
     ind="1/1 1/1 2/2 2/2", uni={"UN": "5/5"}, dif={"UN": CERO}, val=CERO, cob="0/0 0/0 0/0",
     reg=["A01 P001 L01 QU", "A02 P002 L02 OK", "A02 P001 L03 VA"], pos=["A01 C -", "A02 C 1"],
     cuar=["sistema 2 configuracion_contradictoria requires_lot", "conteo 2 configuracion_contradictoria requires_lot"],
     atr=["A01 P001 L01 X D", "A02 P002 L02 S D", "A02 P001 L03 X D"])

caso("65-configuracion-invalida", "M-01. «SI» en mayúsculas no es un valor admitido.",
     ["A01 C", "A02 C"],
     ["A01 P001 L01 UN 10 exp=SI", "A02 P002 L02 UN 5 exp=no"],
     ["A01 P001 L01 UN 10", "A02 P002 L02 UN 5"],
     ind="1/1 1/1 2/2 2/2", uni={"UN": "5/5"}, dif={"UN": CERO}, val=CERO, cob="0/0 0/0 0/0",
     reg=["A01 P001 L01 QU", "A02 P002 L02 OK"], pos=["A01 C -", "A02 C 1"],
     cuar=["sistema 2 configuracion_invalida requires_expiry", "conteo 2 configuracion_invalida requires_expiry"],
     atr=["A01 P001 L01 D X", "A02 P002 L02 D N"])

caso("66-hallazgo-sin-configuracion", "M-01. P009 no existe en el sistema: sus atributos no se determinan. El hallazgo de P001 sí tiene configuración.",
     ["A01 C"],
     [f"A01 P001 L01 UN 10 #{V} $2 lot=si exp=si"],
     [f"A01 P001 L01 UN 10 #{V}", "A01 P009 - UN 3", "A01 P001 L05 UN 2 #2027-08-31"],
     ind="1/1 0/1 1/1 1/1", uni={"UN": "10/15"}, dif={"UN": "5 0 5 5"}, val="- 0 - -", cob="1/2 0/0 1/2",
     reg=["A01 P001 L01 OK", "A01 P009 - HN", "A01 P001 L05 HN"], pos=["A01 C 0"],
     atr=["A01 P001 L01 S S", "A01 P001 L05 S S"], nodet=["A01 P009 - lot,expiry"])

caso("67-saldo-cero-sin-lote", "M-01. Un saldo cero sin lote queda vacío aunque el SKU exija lote, y no impide un hallazgo con lote.",
     ["A01 C", "A02 C"],
     ["A01 P001 - UN 0 lot=si", "A01 P002 L02 UN 5 lot=si", "A02 P001 - UN 0 lot=si"],
     ["A01 P002 L02 UN 5", "A02 P001 L01 UN 4"],
     ind="1/1 1/2 2/2 1/1", uni={"UN": "5/9"}, dif={"UN": "4 0 4 4"}, val="- 0 - -", cob="0/1 0/0 0/1",
     reg=["A01 P001 - VA", "A01 P002 L02 OK", "A02 P001 - VA", "A02 P001 L01 HN"], pos=["A01 C 1", "A02 C 0"],
     atr=["A01 P001 - S D", "A01 P002 L02 S D", "A02 P001 - S D", "A02 P001 L01 S D"])

caso("68-rechazo-vencimiento-sin-columna", "M-01. Un SKU del plan exige vencimiento y el conteo no trae la columna.",
     ["A01 C"], [f"A01 P001 L01 UN 10 #{V} exp=si"], ["A01 P001 L01 UN 10"], rechazo=("conteo", "expiry_date"))

caso("69-lote-conocido-no-confirma-otro", "V32-01. Contar L08 no da por inspeccionado el registro del mismo SKU que no tiene lote.",
     ["A01 C"],
     ["A01 P001 - UN 50 $2 lot=si", "A01 P001 L08 UN 20 $2 lot=si"],
     ["A01 P001 L08 UN 20"],
     ind="1/1 0/0 0/1 1/2", uni={"UN": "20/20"}, valor="40/40", dif={"UN": CERO}, val=CERO, cob="0/0 0/0 0/0",
     reg=["A01 P001 - QU", "A01 P001 L08 OK"], pos=["A01 X -"], cuar=["sistema 2 atributo_ausente lot"],
     atr=["A01 P001 - S D", "A01 P001 L08 S D"])

caso("70-registro-sin-lote-confirmado", "V32-01. Una línea con el lote vacío, con cero (A01) o con cantidad (A02), confirma la inspección. El registro sigue en cuarentena.",
     ["A01 C", "A02 C"],
     ["A01 P001 - UN 50 lot=si", "A01 P001 L08 UN 20 lot=si", "A02 P002 - UN 30 lot=si"],
     ["A01 P001 - UN 0", "A01 P001 L08 UN 20", "A01 P001 L05 UN 50", "A02 P002 - UN 30"],
     ind="1/1 0/0 2/2 3/3", uni={"UN": "20/20"}, dif={"UN": CERO}, val=CERO, cob="0/0 0/0 0/0",
     reg=["A01 P001 - QU", "A01 P001 L08 OK", "A01 P001 L05 QU", "A02 P002 - QU"], pos=["A01 C -", "A02 C -"],
     cuar=["sistema 2 atributo_ausente lot", "sistema 4 atributo_ausente lot", "conteo 4 lote_ausente_en_sistema lot", "conteo 5 atributo_ausente lot"],
     atr=["A01 P001 - S D", "A01 P001 L08 S D", "A01 P001 L05 S D", "A02 P002 - S D"])

caso("71-configuracion-anterior-al-corte", "V32-02. Los valores de una fecha anterior no contradicen a P001 ni configuran a P002.",
     ["A01 C", "A02 C"],
     ["A01 P001 - UN 10 lot=no", "B09 P001 L01 UN 4 2026-12-01 lot=si", "A02 P002 L02 UN 5 lot=", "B09 P002 L02 UN 4 2026-12-01 lot=no"],
     ["A01 P001 - UN 10", "A02 P002 L02 UN 5"],
     ind="2/2 2/2 2/2 2/2", uni={"UN": "15/15"}, dif={"UN": CERO}, val=CERO, cob="0/0 0/0 0/0",
     reg=["A01 P001 - OK", "A02 P002 L02 OK"], pos=["A01 C 1", "A02 C 1"], atr=["A01 P001 - N D", "A02 P002 L02 D D"])

caso("72-lote-normalizado-con-hu", "V32-03. El campo de lote sigue en la clave, vacío, y la HU conserva su lugar.",
     ["A01 C"],
     ["A01 P001 L77 UN 10 @HU1 lot=no", "A01 P001 - UN 5 @HU2 lot=no"],
     ["A01 P001 - UN 10 @HU1", "A01 P001 L01 UN 4 @HU2"],
     opciones={"use_handling_unit": "si"},
     ind="1/2 0/1 1/1 2/2", uni={"UN": "14/15"}, dif={"UN": "0 -1 -1 1"}, val="0 - - -", cob="0/0 0/1 0/1",
     reg=["A01 P001 |HU1 OK", "A01 P001 |HU2 DC"], pos=["A01 C 0"], ign=["sistema 2", "conteo 3"],
     atr=["A01 P001 |HU1 N D", "A01 P001 |HU2 N D"])

caso("73-rechazo-plan-sin-registros", "V32-04. Como en la v3.1, el plan activa el vencimiento y exige la columna aunque no haya registros ni conteos.",
     ["A01 C"], [], [], opciones={"verify_expiry": "si"}, rechazo=("sistema", "expiry_date"))

caso("74-vencimiento-exigido-fuera-del-plan", "V32-04. P002 exige vencimiento, pero solo está fuera del plan: la columna no es obligatoria.",
     ["A01 C"],
     ["A01 P001 L01 UN 10 exp=no", "B09 P002 L02 UN 5 exp=si"],
     ["A01 P001 L01 UN 10", "B09 P002 L02 UN 5"],
     ind="1/1 1/1 1/1 1/1", uni={"UN": "10/10"}, dif={"UN": CERO}, val=CERO, cob="0/0 0/0 0/0",
     reg=["A01 P001 L01 OK"], pos=["A01 C 1"], fuera=["B09 P002 L02"], atr=["A01 P001 L01 D N"])

caso("75-dos-unidades-de-medida", "M-02. Las cantidades se separan por unidad; los valores se suman. Ningún decimal se redondea.",
     ["A01 C", "A02 C"],
     ["A01 P001 L01 UN 10 $100", "A01 P002 L02 KG 2.5 $40.50", "A02 P003 L03 UN 8 $25", "A02 P004 L04 KG 3 $10"],
     ["A01 P001 L01 UN 12", "A01 P002 L02 KG 2.125", "A02 P003 L03 UN 5", "A02 P004 L04 KG 3.25"],
     opciones={"currency": "CLP"}, moneda="CLP",
     ind="0/4 0/2 2/2 4/4", uni={"UN": "15/20", "KG": "5.125/5.75"}, valor="1241.0625/1533.75",
     dif={"UN": "2 -3 -1 5", "KG": "0.25 -0.375 -0.125 0.625"}, val="202.5 -90.1875 112.3125 292.6875", cob="2/2 2/2 4/4",
     reg=["A01 P001 L01 DC", "A01 P002 L02 DC", "A02 P003 L03 DC", "A02 P004 L04 DC"], pos=["A01 C 0", "A02 C 0"])

caso("76-diferencia-dentro-de-tolerancia", "M-02. P001 es correcto por tolerancia, pero sus 2 unidades sobrantes se informan.",
     ["A01 C"],
     ["A01 P001 L01 UN 10 $3", "A01 P002 L02 UN 10 $3"],
     ["A01 P001 L01 UN 12", "A01 P002 L02 UN 5"],
     params={"tolerancia_unidades": "2", "tolerancia_porcentaje": "0"},
     ind="0/2 0/1 1/1 2/2", tol="1/2 0/1", uni={"UN": "15/22"}, valor="45/66",
     dif={"UN": "2 -5 -3 7"}, val="6 -15 -9 21", cob="1/1 1/1 2/2",
     reg=["A01 P001 L01 OK", "A01 P002 L02 DC"], pos=["A01 C 0"])

caso("77-costo-ausente-en-un-sobrante", "M-02. Falta el costo del único sobrante: los faltantes se valorizan y el resto es N/D.",
     ["A01 C", "A02 C"],
     ["A01 P001 L01 UN 10 $4", "A01 P002 L02 UN 6", "A02 P003 L03 UN 5 $2"],
     ["A01 P001 L01 UN 7", "A01 P002 L02 UN 8", "A02 P003 L03 UN 5"],
     ind="1/3 1/2 2/2 3/3", uni={"UN": "18/23"}, dif={"UN": "2 -3 -1 5"}, val="- -12 - -", cob="0/1 1/1 1/2",
     reg=["A01 P001 L01 DC", "A01 P002 L02 DC", "A02 P003 L03 OK"], pos=["A01 C 0", "A02 C 1"],
     prio=["A01 P001 L01 alta", "A01 P002 L02 alta"])

caso("78-costo-ausente-sin-diferencia", "M-02. Falta el costo de un registro sin diferencia: la exactitud por valor es N/D, las diferencias no.",
     ["A01 C", "A02 C"],
     ["A01 P001 L01 UN 50", "A02 P002 L02 UN 10 $3"],
     ["A01 P001 L01 UN 50", "A02 P002 L02 UN 8"],
     ind="1/2 1/2 2/2 2/2", uni={"UN": "58/60"}, dif={"UN": "0 -2 -2 2"}, val="0 -6 -6 6", cob="0/0 1/1 1/1",
     reg=["A01 P001 L01 OK", "A02 P002 L02 DC"], pos=["A01 C 1", "A02 C 0"])

caso("79-rechazo-moneda-contradictoria", "M-02. Dos monedas en el mismo plan.",
     ["A01 C", "A02 C si currency=USD"], ["A01 P001 L01 UN 10"], ["A01 P001 L01 UN 10"],
     opciones={"currency": "CLP"}, rechazo=("plan", "currency"))

caso("80-rechazo-moneda-mal-escrita", "M-02. La moneda debe tener tres letras mayúsculas.",
     ["A01 C"], ["A01 P001 L01 UN 10"], ["A01 P001 L01 UN 10"], opciones={"currency": "clp"}, rechazo=("plan", "currency"))

caso("81-inventaristas-y-equipos", "M-03. Ambas columnas, con vacíos. El hallazgo cuenta como registro contado; el conteo fuera del plan, no.",
     ["A01 C", "A02 C"],
     ["A01 P001 L01 UN 10", "A01 P002 L02 UN 5", "A02 P003 L03 UN 8", "A02 P004 L04 UN 2"],
     ["A01 P001 L01 UN 10 c=ANA t=E1", "A01 P002 L02 UN 4 c=ANA t=E2", "A02 P003 L03 UN 8 c= t=E1",
      "A02 P004 L04 UN 2 c=LUZ t=", "A02 P009 L09 UN 1 c=LUZ t=E2", "B09 P001 L01 UN 3 c=LUZ t=E2"],
     ind="3/4 0/2 2/2 4/4", uni={"UN": "24/26"}, dif={"UN": "1 -1 0 2"}, val=ND, cob="0/1 0/1 0/2",
     reg=["A01 P001 L01 OK", "A01 P002 L02 DC", "A02 P003 L03 OK", "A02 P004 L04 OK", "A02 P009 L09 HN"],
     pos=["A01 C 0", "A02 C 0"], fuera=["B09 P001 L01"],
     inv={"counter_id": ["ANA 2 1 2 1 1", "LUZ 2 1 1 1 1", "- 1 1 1 1 1"], "team_id": ["E1 2 2 2 2 2", "E2 2 2 1 0 0", "- 1 1 1 1 1"]})

caso("82-solo-equipo", "M-03. Solo viene el equipo: no hay agrupación por inventarista.",
     ["A01 C"], ["A01 P001 L01 UN 10"], ["A01 P001 L01 UN 10 t=E1"],
     ind="1/1 1/1 1/1 1/1", uni={"UN": "10/10"}, dif={"UN": CERO}, val=CERO, cob="0/0 0/0 0/0",
     reg=["A01 P001 L01 OK"], pos=["A01 C 1"], inv={"team_id": ["E1 1 1 1 1 1"]})

caso("83-dos-personas-en-una-posicion", "M-03. La posición cuenta una vez para cada persona. P002 es correcto solo por tolerancia.",
     ["A01 C"],
     ["A01 P001 L01 UN 10", "A01 P002 L02 UN 5"],
     ["A01 P001 L01 UN 10 c=ANA", "A01 P002 L02 UN 6 c=LUZ"],
     params={"tolerancia_unidades": "1", "tolerancia_porcentaje": "0"},
     ind="1/2 0/1 1/1 2/2", tol="2/2 1/1", uni={"UN": "15/16"}, dif={"UN": "1 0 1 1"}, val="- 0 - -", cob="0/1 0/0 0/1",
     reg=["A01 P001 L01 OK", "A01 P002 L02 OK"], pos=["A01 C 1"],
     inv={"counter_id": ["ANA 1 1 1 1 1", "LUZ 1 1 1 1 0"]})

caso("84-dos-personas-en-un-registro", "M-03. Dos líneas del mismo registro son un duplicado: cuentan para ambas y no entran en el IRA de ninguna.",
     ["A01 C"],
     ["A01 P001 L01 UN 50"],
     ["A01 P001 L01 UN 30 c=ANA", "A01 P001 L01 UN 20 c=LUZ"],
     ind="0/0 0/0 1/1 1/1", uni={}, dif={}, val=ND, cob="0/0 0/0 0/0",
     reg=["A01 P001 L01 QU"], pos=["A01 C -"], cuar=["conteo 2 clave_duplicada -", "conteo 3 clave_duplicada -"],
     inv={"counter_id": ["ANA 1 1 0 0 0", "LUZ 1 1 0 0 0"]})


caso("85-vencimiento-invalido", "BEN-02. 2027-02-30 y 2027-06-31 no existen. Solo van a cuarentena donde el vencimiento es exigible y hay existencias contadas.",
     ["A01 C", "A02 C", "A03 C", "A04 C"],
     ["A01 P001 L01 UN 10 #2027-02-30 exp=si", f"A02 P002 L02 UN 5 #{V} exp=si", "A03 P003 L03 UN 4 #2027-02-30 exp=no", "A04 P004 L04 UN 3 #2027-02-30 exp=si"],
     ["A01 P001 L01 UN 10 #2027-02-30", "A02 P002 L02 UN 5 #2027-06-31", "A03 P003 L03 UN 4 #2027-02-30", "A04 P004 L04 UN 0 #2027-02-30"],
     ind="1/2 1/2 4/4 4/4", uni={"UN": "4/7"}, dif={"UN": "0 -3 -3 3"}, val="0 - - -", cob="0/0 0/1 0/1",
     reg=["A01 P001 L01 QU", "A02 P002 L02 QU", "A03 P003 L03 OK", "A04 P004 L04 DC"],
     pos=["A01 C -", "A02 C -", "A03 C 1", "A04 C 0"],
     cuar=["sistema 2 fecha_invalida expiry_date", "conteo 2 fecha_invalida expiry_date", "conteo 3 fecha_invalida expiry_date"],
     atr=["A01 P001 L01 D S", "A02 P002 L02 D S", "A03 P003 L03 D N", "A04 P004 L04 D S"])

caso("86-errores-en-ambas-configuraciones", "BEN-03. P001 repite el motivo en dos columnas y P002 tiene un motivo distinto en cada una. Se informa cada columna.",
     ["A01 C", "A02 C", "A03 C"],
     ["A01 P001 L01 UN 10 lot=si exp=si", "B09 P001 L01 UN 3 lot=no exp=no", "A02 P002 L02 UN 5 lot=SI exp=si", "B09 P002 L02 UN 2 lot= exp=no", "A03 P003 L03 UN 4 lot=si exp=no"],
     ["A01 P001 L01 UN 10", "A02 P002 L02 UN 5", "A03 P003 L03 UN 4"],
     ind="1/1 1/1 3/3 3/3", uni={"UN": "4/4"}, dif={"UN": CERO}, val=CERO, cob="0/0 0/0 0/0",
     reg=["A01 P001 L01 QU", "A02 P002 L02 QU", "A03 P003 L03 OK"], pos=["A01 C -", "A02 C -", "A03 C 1"],
     cuar=["sistema 2 configuracion_contradictoria requires_lot", "sistema 2 configuracion_contradictoria requires_expiry",
           "sistema 4 configuracion_invalida requires_lot", "sistema 4 configuracion_contradictoria requires_expiry",
           "conteo 2 configuracion_contradictoria requires_lot", "conteo 2 configuracion_contradictoria requires_expiry",
           "conteo 3 configuracion_invalida requires_lot", "conteo 3 configuracion_contradictoria requires_expiry"],
     atr=["A01 P001 L01 X X", "A02 P002 L02 X X", "A03 P003 L03 S N"])

caso("87-vencimiento-y-cantidad", "BEN-04. P001 difiere en vencimiento y cantidad: es un solo registro incorrecto y su faltante se informa completo. P003 difiere solo en vencimiento.",
     ["A01 C", "A02 C"],
     [f"A01 P001 L01 UN 10 #{V} $4 exp=si", f"A01 P002 L02 UN 5 #{V} $2 exp=si", f"A02 P003 L03 UN 6 #{V} $1 exp=si"],
     ["A01 P001 L01 UN 7 #2027-05-31", f"A01 P002 L02 UN 7 #{V}", "A02 P003 L03 UN 6 #2027-05-31"],
     ind="0/3 0/2 2/2 3/3", uni={"UN": "18/23"}, valor="44/60",
     dif={"UN": "2 -3 -1 5"}, val="4 -12 -8 16", cob="1/1 1/1 2/2",
     reg=["A01 P001 L01 AI", "A01 P002 L02 DC", "A02 P003 L03 AI"], pos=["A01 C 0", "A02 C 0"],
     prio=["A01 P002 L02 alta"], atr=["A01 P001 L01 D S", "A01 P002 L02 D S", "A02 P003 L03 D S"])

caso("88-fecha-de-corte-invalida", "BEN-02. Una fecha inexistente es un dato inválido y va a cuarentena; una fecha válida distinta del corte es no conciliable.",
     ["A01 C", "A02 C", "A03 C"],
     ["A01 P001 L01 UN 10 2026-02-30", "A02 P002 L02 UN 5", "A03 P003 L03 UN 4 2026-12-29"],
     ["A01 P001 L01 UN 10", "A02 P002 L02 UN 5 2026-12-32", "A03 P003 L03 UN 4"],
     ind="0/0 0/0 3/3 3/3", uni={}, dif={}, val=ND, cob="0/0 0/0 0/0",
     reg=["A01 P001 L01 QU", "A02 P002 L02 QU", "A03 P003 L03 NX"], pos=["A01 C -", "A02 C -", "A03 C -"],
     cuar=["sistema 2 fecha_invalida snapshot_date", "conteo 3 fecha_invalida count_date"])


def sitio(pos):
    return [x.replace("?", "") for x in (pos.split(":") if ":" in pos else ["W1", pos])]


def filas(lineas, cantidad, fecha):
    marcas = {"@": "handling_unit", "%": "stock_status", "#": "expiry_date", "$": "unit_cost"}
    nombres = {"lot": "requires_lot", "exp": "requires_expiry", "c": "counter_id", "t": "team_id"}
    extras = [n for m, n in marcas.items() if any(m in x for x in lineas)]
    extras += [n for m, n in nombres.items() if any(f" {m}=" in x for x in lineas)]
    salida = [["warehouse", "location", "sku", "lot", "uom", cantidad, fecha, *extras]]
    for linea in lineas:
        if linea == "VACIA":
            salida.append([""] * len(salida[0]))
            continue
        pos, sku, lote, uom, cant, *resto = linea.split()
        f, ex = CORTE, dict.fromkeys(extras, "")
        for r in resto:
            if r[0] in marcas:
                ex[marcas[r[0]]] = r[1:]
            elif "=" in r:
                ex[nombres[r.split("=")[0]]] = r.split("=")[1]
            else:
                f = r
        salida.append([*sitio(pos), sku, "" if lote == "-" else lote, uom, "" if cant == "~" else cant, f, *ex.values()])
    return salida


def guardar(ruta, tabla, formato):
    b = io.StringIO()
    csv.writer(b, delimiter=";" if formato == "excel" else ",", lineterminator="\n").writerows(tabla)
    ruta.write_bytes(b.getvalue().encode("cp1252" if formato == "excel" else "utf-8"))


def clave(texto):
    pos, sku, lote = texto.split()
    return "|".join([*sitio(pos), sku, ""]) + ("" if lote == "-" else lote)


def par(t):
    n, d = t.split("/")
    return {"numerador": n, "denominador": d}


def esperado(que, e):
    if "rechazo" in e:
        return {"descripcion": que, "rechazado": {"archivo": e["rechazo"][0], "columna": e["rechazo"][1]}}
    ira, ila, cum, ava = e["ind"].split()
    ira_t, ila_t = e.get("tol", f"{ira} {ila}").split()
    posiciones = {}
    for p in e["pos"]:
        n, a, i, *v = p.split()
        posiciones["|".join(sitio(n))] = {"avance": DECL[a], "ila": None if i == "-" else int(i), "vacia_confirmada": bool(v)}
    r = {
        "descripcion": que, "rechazado": None,
        "indicadores": {
            "ira_estricto": par(ira), "ira": par(ira_t), "ila_estricto": par(ila), "ila": par(ila_t),
            "cumplimiento": par(cum), "avance_registros": par(ava),
            "exactitud_unidades": {u: par(v) for u, v in e["uni"].items()},
            "exactitud_valor": par(e["valor"]) if "valor" in e else None,
        },
        "registros": {clave(x.rsplit(" ", 1)[0]): ESTADOS[x.rsplit(" ", 1)[1]] for x in e["reg"]},
        "posiciones": posiciones,
        "compensaciones": [dict(zip(("tipo", "grupo", "k"), c.split()), provisional=c.endswith("provisional")) for c in e.get("comp", [])],
        "cuarentena": [{"archivo": a, "fila": int(f), "motivo": m, **({"columna": None if c[0] == "-" else c[0]} if c else {})}
                       for a, f, m, *c in (x.split() for x in e.get("cuar", []))],
        "costos_invalidos": e.get("malcosto", []),
        "fuera_del_plan": [clave(x) for x in e.get("fuera", [])],
    }
    if "prio" in e:
        r["prioridad"] = [{"registro": clave(x.rsplit(" ", 1)[0]), "nivel": x.rsplit(" ", 1)[1]} for x in e["prio"]]
    if "dif" in e:
        r.update(ampliacion(e, r["registros"]))
    return r


def ampliacion(e, registros):
    magnitudes = ("sobrantes", "faltantes", "neta", "absoluta")
    exige = {"S": "si", "N": "no", "D": "sin_declarar", "X": "en_conflicto"}
    fila = lambda x: dict(zip(("codigo", "contados", "posiciones", "evaluados", "correctos", "correctos_estricto"),
                              (None if x[0] == "-" else x[0], *map(int, x[1:]))))
    sob, fal, tot = map(par, e["cob"].split())
    atributos = {k: {"lot": "sin_declarar", "expiry": "sin_declarar"} for k in registros}
    for x in e.get("atr", []):
        *k, lote, venc = x.split()
        atributos[clave(" ".join(k))] = {"lot": exige[lote], "expiry": exige[venc]}
    return {
        "diferencias": {
            "cantidad": {u: dict(zip(magnitudes, v.split())) for u, v in e["dif"].items()},
            "valor": {m: None if v == "-" else v for m, v in zip(magnitudes, e["val"].split())},
            "cobertura": dict(zip(magnitudes, (sob, fal, tot, tot))), "moneda": e.get("moneda"),
        },
        "inventaristas": {c: [fila(x.split()) for x in e["inv"][c]] if c in e.get("inv", {}) else None for c in ("counter_id", "team_id")},
        "atributos": atributos,
        "atributos_no_determinados": {clave(" ".join(x.split()[:3])): x.split()[3].split(",") for x in e.get("nodet", [])},
        "lotes_ignorados": [{"archivo": a, "fila": int(f)} for a, f in (x.split() for x in e.get("ign", []))],
    }


def main():
    shutil.rmtree(RAIZ, ignore_errors=True)
    shutil.rmtree(RAIZ_32, ignore_errors=True)
    for nombre, que, plan, sistema, conteo, e in CASOS:
        d = (RAIZ_32 if int(nombre[:2]) >= 57 else RAIZ) / nombre
        d.mkdir(parents=True)
        op, fmt = e.get("opciones", {}), e.get("formato")
        t = [["plan_id", "cutoff_date", "warehouse", "location", "inspection_status", "no_movements_confirmed", *op]]
        for p in plan:
            if p == "VACIA":
                t.append([""] * len(t[0]))
                continue
            pos, decl, *mov = p.split()
            cambios = dict(m.split("=") for m in mov if "=" in m)
            mov = [m for m in mov if "=" not in m]
            mov = {"~": ""}.get(mov[0], mov[0]) if mov else "si"
            f = dict(zip(t[0], ["PLAN-" + nombre[:2], CORTE, *sitio(pos), DECL[decl], mov, *op.values()]))
            t.append(list({**f, **cambios}.values()))
        tablas = {"plan": t, "sistema": filas(sistema, "system_qty", "snapshot_date"), "conteo": filas(conteo, "counted_qty", "count_date")}
        if "quitar" in e:
            arch, col = e["quitar"]
            i = tablas[arch][0].index(col)
            tablas[arch] = [f[:i] + f[i + 1:] for f in tablas[arch]]
        for n, tabla in tablas.items():
            guardar(d / f"{n}.csv", tabla, fmt)
        par_ = e.get("params", {"tolerancia_unidades": "0", "tolerancia_porcentaje": "0"})
        for n, obj in (("parametros", par_), ("esperado", esperado(que, e))):
            (d / f"{n}.json").write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(len(CASOS), "casos escritos")


if __name__ == "__main__":
    main()

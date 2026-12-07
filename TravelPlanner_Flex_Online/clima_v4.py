"""Actual weather forecast; never substitutes dates outside the API horizon."""
import json
from urllib.parse import urlencode
from urllib.request import urlopen

FIELDS=('temperature_2m_max','temperature_2m_min','precipitation_probability_max','weather_code')
def forecast(lat,lon,start,end,label,fetch=urlopen):
    params=urlencode({'latitude':lat,'longitude':lon,'daily':','.join(FIELDS),'timezone':'auto','forecast_days':16})
    result={'fuente':'Open-Meteo','ubicacion':label,'clima':None,'es_pronostico_real':False,'nota':'','fecha_inicio':start,'fecha_fin':end}
    try:
        with fetch('https://api.open-meteo.com/v1/forecast?'+params,timeout=8) as r: payload=json.load(r)
        daily=payload['daily']; dates=daily['time']; idx=[i for i,d in enumerate(dates) if start<=d<=end]
        if idx:
            result['clima']={'time':[dates[i] for i in idx],**{k:[daily.get(k,[])[i] if i<len(daily.get(k,[])) else None for i in idx] for k in FIELDS}}
            result['es_pronostico_real']=True
            result['nota']='Pronóstico real disponible para estas fechas. Puede cambiar.'
            if dates[idx[0]]!=start or dates[idx[-1]]!=end:result['nota']+=' Las demás fechas del viaje aún no tienen pronóstico disponible.'
        else:result['nota']='Las fechas del viaje están fuera del intervalo disponible del pronóstico (hasta 16 días). No se muestran fechas ajenas al viaje.'
    except Exception:result['nota']='No se pudo consultar Open-Meteo. Intenta más tarde; no se generaron datos simulados.'
    return result

class RoverScanError(Exception): pass
class ConfiguracionError(RoverScanError): pass
class TelemetriaCorruptaError(RoverScanError): pass
class ValorInvalidoError(RoverScanError): pass
class DesconexionError(RoverScanError): pass
class PersistenciaError(RoverScanError): pass
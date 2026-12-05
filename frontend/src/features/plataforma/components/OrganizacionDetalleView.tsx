"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  Divider,
  FormControlLabel,
  Grid,
  IconButton,
  Paper,
  Skeleton,
  Switch,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import { ArrowLeft, Ban, CheckCircle2, LogIn, Trash2 } from "lucide-react";
import { parseApiError } from "@/utils/apiError";
import { formatDate } from "@/utils/format";
import { notifyError, notifySuccess } from "@/utils/notify";
import {
  cambiarEstadoOrganizacion,
  type ConsumoProveedor,
  crearDominio,
  eliminarDominio,
  marcarDominioPrincipal,
  obtenerMetricas,
  obtenerOrganizacion,
  PLATAFORMA_KEYS,
} from "../api";
import { iniciarSoporte } from "../sesionSoporte";
import { ConfirmDialog } from "./ConfirmDialog";

function Dato({ etiqueta, valor }: { etiqueta: string; valor: React.ReactNode }) {
  return (
    <Box>
      <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>
        {etiqueta}
      </Typography>
      <Typography variant="body2" sx={{ fontWeight: 600 }}>
        {valor || "—"}
      </Typography>
    </Box>
  );
}

function Cargando() {
  return <Skeleton variant="rounded" height={180} />;
}

function ErrorCarga({ error, mensaje }: { error: unknown; mensaje: string }) {
  return <Alert severity="error">{parseApiError(error, mensaje).message}</Alert>;
}

export function OrganizacionDetalleView({ id }: { id: number }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [confirmar, setConfirmar] = useState<"suspender" | "reactivar" | "entrar" | null>(null);
  const [procesando, setProcesando] = useState(false);
  const [dominioNuevo, setDominioNuevo] = useState("");
  const [dominioPrincipal, setDominioPrincipal] = useState(false);

  const orgQuery = useQuery({
    queryKey: PLATAFORMA_KEYS.organizacion(id),
    queryFn: () => obtenerOrganizacion(id),
  });
  const metricasQuery = useQuery({
    queryKey: PLATAFORMA_KEYS.metricas(id),
    queryFn: () => obtenerMetricas(id),
  });

  const org = orgQuery.data;
  const activa = org?.estado === "activa";

  const refrescar = () => {
    queryClient.invalidateQueries({ queryKey: PLATAFORMA_KEYS.organizaciones });
    queryClient.invalidateQueries({ queryKey: PLATAFORMA_KEYS.organizacion(id) });
    queryClient.invalidateQueries({ queryKey: PLATAFORMA_KEYS.metricas(id) });
  };

  const ejecutarConfirmacion = async () => {
    if (!org || !confirmar) return;
    setProcesando(true);
    try {
      if (confirmar === "entrar") {
        await iniciarSoporte(queryClient, { id: org.id, nombre: org.nombre ?? "" });
        setConfirmar(null);
        router.push("/");
        return;
      }
      await cambiarEstadoOrganizacion(org.id, confirmar);
      notifySuccess(confirmar === "suspender" ? "Organización suspendida." : "Organización reactivada.");
      refrescar();
      setConfirmar(null);
    } catch (err) {
      notifyError(err, "No se pudo completar la acción.");
    } finally {
      setProcesando(false);
    }
  };

  const agregarDominio = async () => {
    const valor = dominioNuevo.trim();
    if (!valor) return;
    try {
      await crearDominio(id, valor, dominioPrincipal);
      setDominioNuevo("");
      setDominioPrincipal(false);
      notifySuccess("Dominio añadido.");
      refrescar();
    } catch (err) {
      notifyError(err, "No se pudo añadir el dominio.");
    }
  };

  const hacerPrincipal = async (dominioId: number) => {
    try {
      await marcarDominioPrincipal(id, dominioId);
      notifySuccess("Dominio principal actualizado.");
      refrescar();
    } catch (err) {
      notifyError(err, "No se pudo cambiar el dominio principal.");
    }
  };

  const quitarDominio = async (dominioId: number) => {
    try {
      await eliminarDominio(id, dominioId);
      notifySuccess("Dominio eliminado.");
      refrescar();
    } catch (err) {
      notifyError(err, "No se pudo eliminar el dominio.");
    }
  };

  return (
    <Box sx={{ maxWidth: 1100, mx: "auto", display: "flex", flexDirection: "column", gap: 2.5 }}>
      <Button component={Link} href="/plataforma" startIcon={<ArrowLeft size={16} />} sx={{ alignSelf: "flex-start" }}>
        Organizaciones
      </Button>

      {orgQuery.isError ? (
        <ErrorCarga error={orgQuery.error} mensaje="No se pudo cargar la organización." />
      ) : !org ? (
        <Skeleton variant="rounded" height={96} />
      ) : (
        <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 2 }}>
          <Box>
            <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap" }}>
              <Typography variant="h5" sx={{ fontWeight: 800 }}>
                {org.nombre}
              </Typography>
              <Chip
                size="small"
                label={activa ? "Activa" : "Suspendida"}
                color={activa ? "success" : "warning"}
                variant="outlined"
              />
            </Box>
            <Typography variant="body2" color="text.secondary">
              Creada el {formatDate(org.creado_en)}
            </Typography>
          </Box>
          <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
            <Tooltip title={activa ? "" : "No se puede entrar a una organización suspendida"}>
              <span>
                <Button
                  variant="outlined"
                  startIcon={<LogIn size={16} />}
                  disabled={!activa}
                  onClick={() => setConfirmar("entrar")}
                >
                  Entrar como
                </Button>
              </span>
            </Tooltip>
            {activa ? (
              <Button color="warning" variant="outlined" startIcon={<Ban size={16} />} onClick={() => setConfirmar("suspender")}>
                Suspender
              </Button>
            ) : (
              <Button color="success" variant="outlined" startIcon={<CheckCircle2 size={16} />} onClick={() => setConfirmar("reactivar")}>
                Reactivar
              </Button>
            )}
          </Box>
        </Box>
      )}

      {org && (
        <Grid container spacing={2}>
          <Grid size={{ xs: 12, md: 6 }}>
            <Card variant="outlined" sx={{ height: "100%" }}>
              <CardContent sx={{ display: "grid", gap: 2, gridTemplateColumns: "1fr 1fr" }}>
                <Dato etiqueta="Slug (respaldo de login)" valor={org.slug} />
                <Dato etiqueta="Nombre corto" valor={org.nombre_corto} />
                <Dato etiqueta="Zona horaria" valor={org.zona_horaria} />
                <Dato etiqueta="Idioma" valor={org.idioma} />
                <Dato etiqueta="Correo de contacto" valor={org.correo_contacto} />
                <Dato etiqueta="Teléfono" valor={org.telefono_contacto} />
              </CardContent>
            </Card>
          </Grid>

          <Grid size={{ xs: 12, md: 6 }}>
            <Card variant="outlined" sx={{ height: "100%" }}>
              <CardContent sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
                <Typography variant="subtitle1" sx={{ fontWeight: 750 }}>
                  Uso
                </Typography>
                {metricasQuery.isPending ? (
                  <Cargando />
                ) : metricasQuery.isError ? (
                  <ErrorCarga error={metricasQuery.error} mensaje="No se pudieron cargar las métricas." />
                ) : (
                  <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: "1fr 1fr" }}>
                    <Dato etiqueta="Usuarios" valor={`${metricasQuery.data.usuarios.total} (${metricasQuery.data.usuarios.activos} activos)`} />
                    <Dato etiqueta="Canales" valor={`${metricasQuery.data.canales.total} (${metricasQuery.data.canales.activos} activos)`} />
                    <Dato etiqueta="Conversaciones del mes" valor={metricasQuery.data.conversaciones_mes} />
                    <Dato etiqueta="Proveedores de IA activos" valor={metricasQuery.data.consumo_ia.length} />
                  </Box>
                )}
              </CardContent>
            </Card>
          </Grid>

          <Grid size={{ xs: 12 }}>
            <Card variant="outlined">
              <CardContent sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
                <Typography variant="subtitle1" sx={{ fontWeight: 750 }}>
                  Consumo de IA
                </Typography>
                {metricasQuery.isPending ? (
                  <Cargando />
                ) : metricasQuery.isError ? (
                  <ErrorCarga error={metricasQuery.error} mensaje="No se pudo cargar el consumo de IA." />
                ) : metricasQuery.data.consumo_ia.length === 0 ? (
                  <Typography variant="body2" color="text.secondary">
                    Esta organización no tiene proveedores de IA activos.
                  </Typography>
                ) : (
                  <TableContainer component={Paper} variant="outlined">
                    <Table size="small">
                      <TableHead>
                        <TableRow>
                          <TableCell>Proveedor</TableCell>
                          <TableCell align="right">Día (gasto / tope)</TableCell>
                          <TableCell align="right">Mes (gasto / tope)</TableCell>
                          <TableCell>Estado</TableCell>
                        </TableRow>
                      </TableHead>
                      <TableBody>
                        {(metricasQuery.data.consumo_ia as unknown as ConsumoProveedor[]).map((p) => (
                          <TableRow key={p.proveedor_id}>
                            <TableCell>{p.proveedor}</TableCell>
                            <TableCell align="right">{formatearTope(p.diario)}</TableCell>
                            <TableCell align="right">{formatearTope(p.mensual)}</TableCell>
                            <TableCell>
                              {p.bloqueado ? (
                                <Chip size="small" color="error" label="Bloqueado" />
                              ) : p.alerta_80 ? (
                                <Chip size="small" color="warning" label="Alerta de consumo" />
                              ) : (
                                <Chip size="small" variant="outlined" label="Normal" />
                              )}
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </TableContainer>
                )}
              </CardContent>
            </Card>
          </Grid>

          <Grid size={{ xs: 12 }}>
            <Card variant="outlined">
              <CardContent sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
                <Typography variant="subtitle1" sx={{ fontWeight: 750 }}>
                  Dominios
                </Typography>
                {org.dominios.length === 0 ? (
                  <Typography variant="body2" color="text.secondary">
                    Sin dominios. La organización solo puede resolverse por su slug.
                  </Typography>
                ) : (
                  <Box component="ul" sx={{ m: 0, pl: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 1 }}>
                    {org.dominios.map((d) => (
                      <Box component="li" key={d.id} sx={{ display: "flex", alignItems: "center", gap: 1 }}>
                        <Typography variant="body2" sx={{ fontWeight: 600, flex: 1 }}>
                          {d.dominio}
                        </Typography>
                        {d.es_principal ? (
                          <Chip size="small" color="primary" label="Principal" />
                        ) : (
                          <Button size="small" onClick={() => hacerPrincipal(d.id)}>
                            Hacer principal
                          </Button>
                        )}
                        <Tooltip title="Eliminar dominio">
                          <IconButton size="small" color="error" onClick={() => quitarDominio(d.id)}>
                            <Trash2 size={15} />
                          </IconButton>
                        </Tooltip>
                      </Box>
                    ))}
                  </Box>
                )}
                <Divider />
                <Box sx={{ display: "flex", gap: 2, alignItems: "center", flexWrap: "wrap" }}>
                  <TextField
                    size="small"
                    label="Nuevo dominio"
                    placeholder="ejemplo.cible.app"
                    value={dominioNuevo}
                    onChange={(e) => setDominioNuevo(e.target.value)}
                    sx={{ minWidth: 260 }}
                  />
                  <FormControlLabel
                    control={<Switch checked={dominioPrincipal} onChange={(e) => setDominioPrincipal(e.target.checked)} />}
                    label="Principal"
                  />
                  <Button variant="contained" onClick={agregarDominio} disabled={!dominioNuevo.trim()}>
                    Añadir dominio
                  </Button>
                </Box>
              </CardContent>
            </Card>
          </Grid>

          <Grid size={{ xs: 12 }}>
            <Alert severity="info">
              La API de plataforma no lista los usuarios de cada organización todavía: aquí se muestran solo los totales.
            </Alert>
          </Grid>
        </Grid>
      )}

      <ConfirmDialog
        open={confirmar === "suspender"}
        titulo="Suspender organización"
        mensaje="Sus usuarios no podrán iniciar sesión ni renovar la sesión hasta que la reactives."
        textoConfirmar="Suspender"
        color="warning"
        cargando={procesando}
        onCancelar={() => setConfirmar(null)}
        onConfirmar={ejecutarConfirmacion}
      />
      <ConfirmDialog
        open={confirmar === "reactivar"}
        titulo="Reactivar organización"
        mensaje="Sus usuarios volverán a poder iniciar sesión."
        textoConfirmar="Reactivar"
        cargando={procesando}
        onCancelar={() => setConfirmar(null)}
        onConfirmar={ejecutarConfirmacion}
      />
      <ConfirmDialog
        open={confirmar === "entrar"}
        titulo="Entrar como la organización"
        mensaje="Vas a entrar con un token de soporte de vida corta como su administrador. La acción queda en la bitácora de auditoría y verás un aviso para salir en cualquier momento."
        textoConfirmar="Entrar"
        cargando={procesando}
        onCancelar={() => setConfirmar(null)}
        onConfirmar={ejecutarConfirmacion}
      />
    </Box>
  );
}

function formatearTope(p: ConsumoProveedor["diario"]): string {
  const gasto = `${p.gasto_usd} USD`;
  if (p.tope_usd === null || p.porcentaje === null) return `${gasto} (sin tope)`;
  return `${gasto} / ${p.tope_usd} USD (${p.porcentaje}%)`;
}

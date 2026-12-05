"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Alert,
  Box,
  Button,
  Chip,
  Paper,
  Skeleton,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Typography,
} from "@mui/material";
import { Building2, Plus } from "lucide-react";
import { parseApiError } from "@/utils/apiError";
import { formatDate } from "@/utils/format";
import { listarOrganizaciones, PLATAFORMA_KEYS } from "../api";
import { NuevaOrganizacionDialog } from "./NuevaOrganizacionDialog";

export function OrganizacionesView() {
  const [dialogoAbierto, setDialogoAbierto] = useState(false);

  const { data, isPending, isError, error } = useQuery({
    queryKey: PLATAFORMA_KEYS.organizaciones,
    queryFn: () => listarOrganizaciones(),
  });

  return (
    <Box sx={{ maxWidth: 1100, mx: "auto", display: "flex", flexDirection: "column", gap: 2.5 }}>
      <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 2 }}>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
          <Building2 size={24} />
          <Box>
            <Typography variant="h5" sx={{ fontWeight: 800 }}>
              Organizaciones de la plataforma
            </Typography>
            <Typography variant="body2" color="text.secondary">
              Alta, dominios, uso y estado de cada organización del despliegue.
            </Typography>
          </Box>
        </Box>
        <Button variant="contained" startIcon={<Plus size={16} />} onClick={() => setDialogoAbierto(true)}>
          Nueva organización
        </Button>
      </Box>

      {isPending ? (
        <Skeleton variant="rounded" height={240} />
      ) : isError ? (
        <Alert severity="error">{parseApiError(error, "No se pudieron cargar las organizaciones.").message}</Alert>
      ) : data.results.length === 0 ? (
        <Alert severity="info">Todavía no hay organizaciones. Crea la primera con «Nueva organización».</Alert>
      ) : (
        <TableContainer component={Paper} variant="outlined">
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Organización</TableCell>
                <TableCell>Slug</TableCell>
                <TableCell>Dominio principal</TableCell>
                <TableCell>Estado</TableCell>
                <TableCell>Creada</TableCell>
                <TableCell align="right" />
              </TableRow>
            </TableHead>
            <TableBody>
              {data.results.map((org) => {
                const principal = org.dominios.find((d) => d.es_principal) ?? org.dominios[0];
                return (
                  <TableRow key={org.id} hover>
                    <TableCell sx={{ fontWeight: 650 }}>{org.nombre}</TableCell>
                    <TableCell>{org.slug || "—"}</TableCell>
                    <TableCell>{principal?.dominio || "—"}</TableCell>
                    <TableCell>
                      <Chip
                        size="small"
                        label={org.estado === "activa" ? "Activa" : "Suspendida"}
                        color={org.estado === "activa" ? "success" : "warning"}
                        variant="outlined"
                      />
                    </TableCell>
                    <TableCell>{formatDate(org.creado_en)}</TableCell>
                    <TableCell align="right">
                      <Button size="small" component={Link} href={`/plataforma/${org.id}`}>
                        Ver detalle
                      </Button>
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </TableContainer>
      )}

      <NuevaOrganizacionDialog open={dialogoAbierto} onCerrar={() => setDialogoAbierto(false)} />
    </Box>
  );
}

import { Stack as MuiStack, type StackProps, type SxProps, type Theme } from "@mui/material";

type Props = StackProps & {
  alignItems?: unknown;
  justifyContent?: unknown;
  flexWrap?: unknown;
};

/** MUI 9 quitó las props de sistema de Stack: este envoltorio las pasa a `sx`. */
export function Stack({ alignItems, justifyContent, flexWrap, sx, ...rest }: Props) {
  const extra = { alignItems, justifyContent, flexWrap } as SxProps<Theme>;
  return <MuiStack {...rest} sx={[extra, ...(Array.isArray(sx) ? sx : [sx])] as SxProps<Theme>} />;
}

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
agregar_selector_dxvk.py  -  poner en la CARPETA RAIZ del proyecto (junto a CMakeLists.txt)

Agrega al launcher de T5Jool, dentro de Settings > graficos, una seccion "DXVK" con:
  * "DXVK version"            submenu para elegir entre el DXVK incluido y los que importaste
  * "Import DXVK (file)"      importa un libdxvk_d3d9.so (arm64), o un .zip / .tar.gz / .tgz que lo contenga
  * "Import DXVK (folder)"    busca en una carpeta (hasta 3 niveles) y importa todos los .so/.zip/.tar.gz de DXVK
  * "Delete selected DXVK"    borra el DXVK importado que esta seleccionado

Como funciona: cada DXVK importado se guarda en  files/dxvk/<nombre>/libdxvk_d3d9.so  (memoria privada
de la app). Al iniciar el juego, GameActivity carga primero ese .so; como libmain.so depende de
"libdxvk_d3d9.so", el linker de Android reutiliza la ya cargada en vez de la del APK.

Soporte .tar.gz / .tgz (marca [DXVK-TARGZ]): el tar se lee en Java puro (GZIPInputStream + lector
tar propio, con nombres largos GNU y pax), sin dependencias nuevas en Gradle.

Uso:
    python3 agregar_selector_dxvk.py             aplica los cambios
    python3 agregar_selector_dxvk.py --revertir  restaura los originales (copias .dxvk-bak / .upgrade-bak)

Funciona sea cual sea el estado del proyecto:
  * proyecto limpio                      -> aplica el selector de DXVK + .tar.gz + deteccion por contenido
  * proyecto con el selector ya aplicado -> solo agrega lo que falte en LauncherActivity.java
  * todo ya aplicado                     -> no hace nada

Deteccion por contenido (marca [DXVK-SNIFF]): el tipo de archivo se decide por sus primeros bytes (gzip,
zip o ELF) y no por el nombre, porque Android renombra las descargas ("dxvk-1.10.3.tar.gz" pasa a
"dxvk-1_10_3_tar.gz"). Si un archivo trae solo DLL de Windows, la app lo dice claramente.

Es idempotente y atomico: si algun punto de anclaje no se encuentra, no modifica ningun archivo.
Solo usa la libreria estandar de Python 3.
"""
import sys
from pathlib import Path

MARK = "[DXVK-SELECTOR]"
MARK_TGZ = "[DXVK-TARGZ]"
MARK_SNIFF = "[DXVK-SNIFF]"
JAVA = Path("android/app/src/main/java/com/joolace/t5jool")
FILES = {
    "settings": JAVA / "T5Settings.java",
    "game": JAVA / "GameActivity.java",
    "launcher": JAVA / "LauncherActivity.java",
}
BAK = ".dxvk-bak"
BAK_TGZ = ".upgrade-bak"


def die(msg):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(1)


def edit(text, old, new, label):
    """Reemplaza `old` (debe aparecer exactamente 1 vez) por `new`."""
    n = text.count(old)
    if n != 1:
        die("no pude aplicar '%s': el punto de anclaje aparece %d veces (esperaba 1). "
            "Este script esta hecho para la version actual del proyecto." % (label, n))
    return text.replace(old, new)


# --------------------------------------------------------------------------------------------
# T5Settings.java
# --------------------------------------------------------------------------------------------
def patch_settings(t):
    t = edit(
        t,
        '    String driver;      // "" = driver di sistema, altrimenti nome della cartella in files/drivers\n',
        '    String driver;      // "" = driver di sistema, altrimenti nome della cartella in files/drivers\n'
        '    String dxvk = "";   // ' + MARK + ' "" = DXVK incluso nell\'APK, altrimenti cartella in files/dxvk\n',
        "T5Settings: campo dxvk",
    )
    t = edit(
        t,
        '    static File driversDir(Context ctx) {\n        return new File(ctx.getFilesDir(), "drivers");\n    }\n',
        '    static File driversDir(Context ctx) {\n        return new File(ctx.getFilesDir(), "drivers");\n    }\n'
        '\n'
        '    // ' + MARK + ' DXVK importati: files/dxvk/<nome>/libdxvk_d3d9.so\n'
        '    static final String DXVK_LIB = "libdxvk_d3d9.so";\n'
        '\n'
        '    static File dxvkDir(Context ctx) {\n'
        '        return new File(ctx.getFilesDir(), "dxvk");\n'
        '    }\n'
        '\n'
        '    /** Libreria DXVK importata e selezionata, o null per usare quella dell\'APK. */\n'
        '    File dxvkLib(Context ctx) {\n'
        '        if (dxvk == null || dxvk.isEmpty())\n'
        '            return null;\n'
        '        File f = new File(new File(dxvkDir(ctx), dxvk), DXVK_LIB);\n'
        '        return f.isFile() ? f : null;\n'
        '    }\n',
        "T5Settings: dxvkDir/dxvkLib",
    )
    t = edit(
        t,
        '        s.driver = p.getString("driver", "");\n',
        '        s.driver = p.getString("driver", "");\n'
        '        s.dxvk = p.getString("dxvk", ""); // ' + MARK + '\n',
        "T5Settings: load",
    )
    t = edit(
        t,
        '            .putString("driver", driver)\n',
        '            .putString("driver", driver)\n'
        '            .putString("dxvk", dxvk == null ? "" : dxvk) // ' + MARK + '\n',
        "T5Settings: save",
    )
    # el nombre del DXVK en los argumentos: queda en game.txt y en settings.txt del zip de logs
    t = edit(
        t,
        '        a.add("--t5-env=BO1_GAME_DIR=" + gameDir);\n',
        '        a.add("--t5-env=BO1_GAME_DIR=" + gameDir);\n'
        '        if (dxvkLib(ctx) != null) // ' + MARK + '\n'
        '            a.add("--t5-env=T5_DXVK_NAME=" + dxvk);\n',
        "T5Settings: argumento T5_DXVK_NAME",
    )
    return t


# --------------------------------------------------------------------------------------------
# GameActivity.java
# --------------------------------------------------------------------------------------------
def patch_game(t):
    return edit(
        t,
        '    public void loadLibraries() {\n        SDL.loadLibrary("SDL2", this);\n',
        '    public void loadLibraries() {\n'
        '        // ' + MARK + ' DXVK importato: si carica PRIMA di libmain.so. libmain.so dipende da "libdxvk_d3d9.so" e il\n'
        '        // linker di Android riusa la libreria gia\' caricata con lo stesso nome invece di quella dell\'APK.\n'
        '        File customDxvk = mSettings.dxvkLib(this);\n'
        '        if (customDxvk != null) {\n'
        '            try {\n'
        '                System.load(customDxvk.getAbsolutePath());\n'
        '                Log.i(TAG, "DXVK importato: " + customDxvk);\n'
        '            } catch (Throwable e) {\n'
        '                Log.w(TAG, "DXVK importato non caricato, uso quello incluso: " + e);\n'
        '            }\n'
        '        }\n'
        '        SDL.loadLibrary("SDL2", this);\n',
        "GameActivity: precarga de DXVK",
    )


# --------------------------------------------------------------------------------------------
# LauncherActivity.java
# --------------------------------------------------------------------------------------------
UI_BLOCK = r'''
        section("DXVK", "Direct3D 9 to Vulkan layer. Import extra builds (arm64 libdxvk_d3d9.so) and pick one here. "
            + "Changing it needs no reinstall; choose the bundled one to go back");
        choice("DXVK version", "Build used by the game", dxvkLabels(), dxvkIndex(), which -> {
            List<String> names = dxvkNames();
            mSettings.dxvk = which == 0 || which > names.size() ? "" : names.get(which - 1);
        });
        card("Import DXVK (file)", "A libdxvk_d3d9.so, or a .zip that contains it", null, chevron(), v -> importDxvkFile());
        card("Import DXVK (folder)", "Imports every DXVK .so / .zip found in the folder", null, chevron(), v -> importDxvkFolder());
        if (!mSettings.dxvk.isEmpty())
            card("Delete selected DXVK", null, mSettings.dxvk, chevron(), v -> deleteDxvk());
'''

RESULT_BLOCK = r'''        if (request == REQ_DXVK_FILE) { // ''' + MARK + r'''
            importDxvkFromUri(data.getData());
            return;
        }
        if (request == REQ_DXVK_FOLDER) {
            importDxvkTree(data.getData());
            return;
        }
'''

METHODS_BLOCK = r'''    // ------------------------------------------------------------------ DXVK importati ''' + MARK + r'''
    private List<String> dxvkNames() {
        List<String> names = new ArrayList<>();
        File[] dirs = T5Settings.dxvkDir(this).listFiles();
        if (dirs != null)
            for (File d : dirs)
                if (d.isDirectory() && new File(d, T5Settings.DXVK_LIB).isFile())
                    names.add(d.getName());
        java.util.Collections.sort(names);
        return names;
    }

    private String[] dxvkLabels() {
        List<String> labels = new ArrayList<>();
        labels.add("Bundled DXVK 2.5.3 (default)");
        labels.addAll(dxvkNames());
        return labels.toArray(new String[0]);
    }

    private int dxvkIndex() {
        int idx = dxvkNames().indexOf(mSettings.dxvk);
        return idx >= 0 ? idx + 1 : 0;
    }

    private void importDxvkFile() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        i.addCategory(Intent.CATEGORY_OPENABLE);
        i.setType("*/*");
        startActivityForResult(i, REQ_DXVK_FILE);
    }

    private void importDxvkFolder() {
        try {
            startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE), REQ_DXVK_FOLDER);
        } catch (Exception e) {
            toast("This device has no folder picker: use \"Import DXVK (file)\"");
        }
    }

    private void deleteDxvk() {
        if (mSettings.dxvk.isEmpty())
            return;
        deleteTree(new File(T5Settings.dxvkDir(this), mSettings.dxvk));
        mSettings.dxvk = "";
        mSettings.save(this);
        showSettings();
    }

    /** nome visibile di un documento scelto dal selettore di file */
    private String uriDisplayName(Uri uri) {
        try (android.database.Cursor c = getContentResolver().query(uri,
                new String[] { android.provider.OpenableColumns.DISPLAY_NAME }, null, null, null)) {
            if (c != null && c.moveToFirst() && c.getString(0) != null)
                return c.getString(0);
        } catch (Exception ignored) {
        }
        String p = uri.getLastPathSegment();
        return p == null ? "dxvk" : p.substring(p.lastIndexOf('/') + 1);
    }

    /** ELF a 64 bit per AArch64: l'unico formato che il gioco puo' caricare */
    private static boolean looksLikeArm64Elf(File f) {
        try (FileInputStream in = new FileInputStream(f)) {
            byte[] h = new byte[20];
            if (in.read(h) < 20)
                return false;
            return h[0] == 0x7f && h[1] == 'E' && h[2] == 'L' && h[3] == 'F' && h[4] == 2 && (h[18] & 0xff) == 183;
        } catch (Exception e) {
            return false;
        }
    }

    /**
     * Copia una libreria DXVK in files/dxvk/<nome>/libdxvk_d3d9.so (o la estrae da uno zip) e controlla che sia
     * una .so arm64. Ritorna il nome della voce creata, o null senza lasciare nulla su disco.
     */
    private String installDxvk(String fileName, InputStream in, boolean isZip) {
        String safe = fileName.replaceAll("(?i)\\.(so|zip)$", "").replaceAll("[^A-Za-z0-9._ -]", "_").trim();
        if (safe.isEmpty() || safe.equalsIgnoreCase("libdxvk_d3d9"))
            safe = "dxvk-" + stamp();
        String name = safe;
        for (int n = 2; new File(T5Settings.dxvkDir(this), name).exists(); n++)
            name = safe + "-" + n;
        File dir = new File(T5Settings.dxvkDir(this), name);
        dir.mkdirs();
        File lib = new File(dir, T5Settings.DXVK_LIB);
        try {
            if (isZip) {
                boolean found = false;
                try (ZipInputStream zis = new ZipInputStream(in)) {
                    ZipEntry e;
                    while (!found && (e = zis.getNextEntry()) != null) {
                        if (e.isDirectory())
                            continue;
                        String base = new File(e.getName()).getName().toLowerCase(Locale.US);
                        if (base.endsWith(".so") && (base.contains("d3d9") || base.contains("dxvk"))) {
                            try (OutputStream os = new FileOutputStream(lib)) {
                                copy(zis, os);
                            }
                            found = true;
                        }
                    }
                }
                if (!found) {
                    deleteTree(dir);
                    return null;
                }
            } else {
                try (OutputStream os = new FileOutputStream(lib)) {
                    copy(in, os);
                }
            }
        } catch (Exception e) {
            deleteTree(dir);
            return null;
        }
        if (lib.length() < 100000 || !looksLikeArm64Elf(lib)) {
            deleteTree(dir);
            return null;
        }
        return name;
    }

    /** un solo file scelto dall'utente: .so o .zip; poi si puo' dargli un nome */
    private void importDxvkFromUri(Uri uri) {
        String fileName = uriDisplayName(uri);
        String name = null;
        try (InputStream in = getContentResolver().openInputStream(uri)) {
            name = installDxvk(fileName, in, fileName.toLowerCase(Locale.US).endsWith(".zip"));
        } catch (Exception e) {
            toast("Import failed: " + e.getMessage());
            return;
        }
        if (name == null) {
            toast("That is not a valid arm64 DXVK library (libdxvk_d3d9.so, or a .zip that contains it)");
            return;
        }
        mSettings.dxvk = name;
        mSettings.save(this);
        toast("DXVK imported and selected: " + name);
        renameDxvkDialog(name);
    }

    private void renameDxvkDialog(final String current) {
        final EditText e = new EditText(this);
        e.setText(current);
        e.setSingleLine(true);
        new AlertDialog.Builder(this, dialogTheme())
            .setTitle("Name for this DXVK")
            .setView(e)
            .setPositiveButton("OK", (d, w) -> {
                String safe = e.getText().toString().replaceAll("[^A-Za-z0-9._ -]", "_").trim();
                if (!safe.isEmpty() && !safe.equals(current)) {
                    File dst = new File(T5Settings.dxvkDir(this), safe);
                    if (dst.exists() || !new File(T5Settings.dxvkDir(this), current).renameTo(dst))
                        toast("Could not use that name, keeping " + current);
                    else {
                        mSettings.dxvk = safe;
                        mSettings.save(this);
                    }
                }
                showSettings();
            })
            .setNegativeButton("Keep name", (d, w) -> showSettings())
            .show();
    }

    /** cartella scelta dall'utente: cerca (fino a 3 livelli) le librerie DXVK e le importa tutte */
    private void importDxvkTree(Uri tree) {
        final int[] count = { 0 };
        final String[] last = { null };
        try {
            scanDxvkFolder(tree, DocumentsContract.getTreeDocumentId(tree), "", 0, count, last);
        } catch (Exception e) {
            toast("Import failed: " + e.getMessage());
            return;
        }
        if (count[0] == 0) {
            toast("No arm64 DXVK library (.so or .zip with d3d9 / dxvk in its name) found in that folder");
            return;
        }
        mSettings.dxvk = last[0];
        mSettings.save(this);
        toast(count[0] + " DXVK imported. Selected: " + last[0]);
        showSettings();
    }

    private void scanDxvkFolder(Uri tree, String docId, String folderName, int depth, int[] count, String[] last) {
        Uri children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, docId);
        List<String[]> items = new ArrayList<>();
        try (android.database.Cursor c = getContentResolver().query(children, new String[] {
                DocumentsContract.Document.COLUMN_DOCUMENT_ID, DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                DocumentsContract.Document.COLUMN_MIME_TYPE }, null, null, null)) {
            while (c != null && c.moveToNext())
                items.add(new String[] { c.getString(0), c.getString(1), c.getString(2) });
        } catch (Exception e) {
            return;
        }
        for (String[] it : items) {
            if (it[1] == null)
                continue;
            String lower = it[1].toLowerCase(Locale.US);
            if (DocumentsContract.Document.MIME_TYPE_DIR.equals(it[2])) {
                if (depth < 3)
                    scanDxvkFolder(tree, it[0], it[1], depth + 1, count, last);
                continue;
            }
            boolean zip = lower.endsWith(".zip");
            if (!(zip || lower.endsWith(".so")) || !(lower.contains("d3d9") || lower.contains("dxvk")))
                continue;
            // un libdxvk_d3d9.so dentro una cartella "dxvk-2.7": la voce si chiama come la cartella
            String base = lower.equals(T5Settings.DXVK_LIB) && !folderName.isEmpty() ? folderName : it[1];
            Uri doc = DocumentsContract.buildDocumentUriUsingTree(tree, it[0]);
            try (InputStream in = getContentResolver().openInputStream(doc)) {
                String name = installDxvk(base, in, zip);
                if (name != null) {
                    count[0]++;
                    last[0] = name;
                }
            } catch (Exception ignored) {
            }
        }
    }

'''


def patch_launcher(t):
    t = edit(
        t,
        "    private static final int REQ_LSFG_DLL = 3;\n",
        "    private static final int REQ_LSFG_DLL = 3;\n"
        "    private static final int REQ_DXVK_FILE = 4; // " + MARK + "\n"
        "    private static final int REQ_DXVK_FOLDER = 5;\n",
        "Launcher: codigos de request",
    )
    t = edit(
        t,
        '        if (!mSettings.driver.isEmpty())\n'
        '            card("Delete selected driver", null, mSettings.driver, chevron(), v -> deleteDriver());\n',
        '        if (!mSettings.driver.isEmpty())\n'
        '            card("Delete selected driver", null, mSettings.driver, chevron(), v -> deleteDriver());\n'
        + UI_BLOCK,
        "Launcher: seccion DXVK en Settings",
    )
    t = edit(
        t,
        "        if (request != REQ_DRIVER)\n            return;\n",
        RESULT_BLOCK + "        if (request != REQ_DRIVER)\n            return;\n",
        "Launcher: onActivityResult",
    )
    t = edit(
        t,
        "    // ------------------------------------------------------------------------------ aggiornamenti\n",
        METHODS_BLOCK + "    // ------------------------------------------------------------------------------ aggiornamenti\n",
        "Launcher: metodos",
    )
    # el DXVK elegido tambien en el informe de errores / info del dispositivo
    t = edit(
        t,
        '            + "Driver: " + (mSettings.driver == null || mSettings.driver.isEmpty() ? "system" : mSettings.driver) + "\\n";\n',
        '            + "Driver: " + (mSettings.driver == null || mSettings.driver.isEmpty() ? "system" : mSettings.driver) + "\\n"\n'
        '            + "DXVK: " + (mSettings.dxvk == null || mSettings.dxvk.isEmpty() ? "bundled" : mSettings.dxvk) + "\\n";\n',
        "Launcher: deviceInfo",
    )
    return t


# --------------------------------------------------------------------------------------------
# Soporte .tar.gz / .tgz (se aplica sobre LauncherActivity.java ya con el selector)
# --------------------------------------------------------------------------------------------
TGZ_METHODS = r'''    // ------------------------------------------------------------------ DXVK en .tar.gz / .tgz ''' + MARK_TGZ + r'''
    private static final int DXVK_KIND_SO = 0;
    private static final int DXVK_KIND_ZIP = 1;
    private static final int DXVK_KIND_TARGZ = 2;

    private static int dxvkKind(String fileName) {
        String l = fileName.toLowerCase(Locale.US);
        if (l.endsWith(".zip"))
            return DXVK_KIND_ZIP;
        if (l.endsWith(".tar.gz") || l.endsWith(".tgz"))
            return DXVK_KIND_TARGZ;
        return DXVK_KIND_SO;
    }

    /** lee exactamente len bytes; false si el flujo termina antes */
    private static boolean readFully(InputStream in, byte[] b, int len) throws java.io.IOException {
        int off = 0;
        while (off < len) {
            int n = in.read(b, off, len - off);
            if (n < 0)
                return false;
            off += n;
        }
        return true;
    }

    private static boolean skipFully(InputStream in, long n) throws java.io.IOException {
        while (n > 0) {
            long s = in.skip(n);
            if (s <= 0) {
                if (in.read() < 0)
                    return false;
                s = 1;
            }
            n -= s;
        }
        return true;
    }

    private static String tarString(byte[] b, int off, int len) {
        int end = off;
        while (end < off + len && b[end] != 0)
            end++;
        return new String(b, off, end - off, java.nio.charset.StandardCharsets.UTF_8);
    }

    private static long tarOctal(byte[] b, int off, int len) {
        if ((b[off] & 0x80) != 0) { // formato GNU base-256 (archivos enormes)
            long v = b[off] & 0x7f;
            for (int i = 1; i < len; i++)
                v = (v << 8) | (b[off + i] & 0xff);
            return v;
        }
        String s = tarString(b, off, len).trim();
        if (s.isEmpty())
            return 0;
        try {
            return Long.parseLong(s, 8);
        } catch (NumberFormatException e) {
            return -1;
        }
    }

    /**
     * Recorre un .tar.gz y copia a `lib` el primer archivo regular *.so cuyo nombre contenga d3d9 o dxvk.
     * Lector tar propio (sin librerias): soporta ustar (prefijo), nombres largos GNU ('L') y pax ('x').
     */
    private boolean extractDxvkFromTarGz(InputStream in, File lib) {
        try (GZIPInputStream gz = new GZIPInputStream(new java.io.BufferedInputStream(in, 65536))) {
            byte[] h = new byte[512];
            String nextName = null; // nombre largo (GNU 'L' o pax 'path') de la entrada siguiente
            while (readFully(gz, h, 512)) {
                boolean empty = true;
                for (int i = 0; i < 512 && empty; i++)
                    empty = h[i] == 0;
                if (empty)
                    break;
                long size = tarOctal(h, 124, 12);
                if (size < 0)
                    return false;
                char type = (char) (h[156] & 0xff);
                String name = tarString(h, 0, 100);
                // el prefijo solo existe en POSIX ustar ("ustar\0" + version "00"); en GNU viejo esos bytes son otra cosa
                if ("ustar".equals(tarString(h, 257, 5)) && h[263] == '0' && h[264] == '0' && h[345] != 0)
                    name = tarString(h, 345, 155) + "/" + name;
                long padded = (size + 511) & ~511L;
                if (type == 'L' || type == 'x' || type == 'g') {
                    if (size > 65536)
                        return false;
                    byte[] meta = new byte[(int) size];
                    if (!readFully(gz, meta, meta.length) || !skipFully(gz, padded - size))
                        return false;
                    if (type == 'L') {
                        nextName = tarString(meta, 0, meta.length);
                    } else if (type == 'x') {
                        for (String line : new String(meta, java.nio.charset.StandardCharsets.UTF_8).split("\n")) {
                            int sp = line.indexOf(' ');
                            if (sp > 0 && line.startsWith("path=", sp + 1))
                                nextName = line.substring(sp + 6);
                        }
                    }
                    continue;
                }
                if (nextName != null) {
                    name = nextName;
                    nextName = null;
                }
                if (type == '0' || type == 0) { // archivo regular
                    String base = name.substring(name.lastIndexOf('/') + 1).toLowerCase(Locale.US);
                    if (size > 0 && base.endsWith(".so") && (base.contains("d3d9") || base.contains("dxvk"))) {
                        try (OutputStream os = new FileOutputStream(lib)) {
                            byte[] buf = new byte[65536];
                            long left = size;
                            while (left > 0) {
                                int n = gz.read(buf, 0, (int) Math.min(buf.length, left));
                                if (n < 0)
                                    return false;
                                os.write(buf, 0, n);
                                left -= n;
                            }
                        }
                        return true;
                    }
                }
                if (!skipFully(gz, padded))
                    return false;
            }
        } catch (Exception e) {
            return false;
        }
        return false;
    }

'''


def patch_targz(t):
    t = edit(t, "import java.util.zip.ZipEntry;\n",
             "import java.util.zip.GZIPInputStream; // " + MARK_TGZ + "\nimport java.util.zip.ZipEntry;\n",
             "TarGz: import GZIPInputStream")
    # textos de la interfaz
    t = edit(t, '"A libdxvk_d3d9.so, or a .zip that contains it"',
             '"A libdxvk_d3d9.so, or a .zip / .tar.gz that contains it"', "TarGz: texto del boton (archivo)")
    t = edit(t, '"Imports every DXVK .so / .zip found in the folder"',
             '"Imports every DXVK .so / .zip / .tar.gz found in the folder"', "TarGz: texto del boton (carpeta)")
    t = edit(t, "(libdxvk_d3d9.so, or a .zip that contains it)",
             "(libdxvk_d3d9.so, or a .zip / .tar.gz that contains it)", "TarGz: toast de error")
    t = edit(t, "(.so or .zip with d3d9 / dxvk in its name)",
             "(.so, .zip or .tar.gz with d3d9 / dxvk in its name)", "TarGz: toast de carpeta vacia")
    # installDxvk: boolean isZip -> int kind
    t = edit(t, "private String installDxvk(String fileName, InputStream in, boolean isZip) {",
             "private String installDxvk(String fileName, InputStream in, int kind) {", "TarGz: firma de installDxvk")
    t = edit(t, r'"(?i)\\.(so|zip)$"', r'"(?i)\\.(tar\\.gz|tgz|so|zip)$"', "TarGz: regex del nombre")
    t = edit(t, "            if (isZip) {\n",
             "            if (kind == DXVK_KIND_TARGZ) { // " + MARK_TGZ + "\n"
             "                if (!extractDxvkFromTarGz(in, lib)) {\n"
             "                    deleteTree(dir);\n"
             "                    return null;\n"
             "                }\n"
             "            } else if (kind == DXVK_KIND_ZIP) {\n", "TarGz: rama tar.gz en installDxvk")
    # importar un archivo
    t = edit(t, 'installDxvk(fileName, in, fileName.toLowerCase(Locale.US).endsWith(".zip"))',
             "installDxvk(fileName, in, dxvkKind(fileName))", "TarGz: tipo en importDxvkFromUri")
    # importar carpeta
    t = edit(t,
             '            boolean zip = lower.endsWith(".zip");\n'
             '            if (!(zip || lower.endsWith(".so")) || !(lower.contains("d3d9") || lower.contains("dxvk")))\n',
             '            int kind = dxvkKind(lower); // ' + MARK_TGZ + '\n'
             '            if (!(kind != DXVK_KIND_SO || lower.endsWith(".so")) || !(lower.contains("d3d9") || lower.contains("dxvk")))\n',
             "TarGz: filtro en scanDxvkFolder")
    t = edit(t, "installDxvk(base, in, zip)", "installDxvk(base, in, kind)", "TarGz: tipo en scanDxvkFolder")
    # metodos nuevos
    t = edit(t, "    /** nome visibile di un documento scelto dal selettore di file */\n",
             TGZ_METHODS + "    /** nome visibile di un documento scelto dal selettore di file */\n", "TarGz: metodos")
    return t


# --------------------------------------------------------------------------------------------
# Deteccion por contenido + aviso de "solo DLL de Windows" (sobre LauncherActivity.java con .tar.gz)
# --------------------------------------------------------------------------------------------
SNIFF_METHODS = r'''    // ------------------------------------------------------------------ tipo por contenido ''' + MARK_SNIFF + r'''
    /** true si el ultimo archivo/carpeta importado traia d3d9.dll de Windows pero ninguna .so de Android */
    private boolean mDxvkOnlyWindows;

    /** El contenido manda sobre el nombre: gzip 1f 8b, zip "PK\3\4", ELF 7f "ELF". Si no se reconoce, vale el nombre. */
    private static int sniffDxvkKind(InputStream in, int fallback) {
        try {
            in.mark(8);
            byte[] m = new byte[4];
            int n = 0;
            while (n < 4) {
                int r = in.read(m, n, 4 - n);
                if (r < 0)
                    break;
                n += r;
            }
            in.reset();
            if (n >= 2 && (m[0] & 0xff) == 0x1f && (m[1] & 0xff) == 0x8b)
                return DXVK_KIND_TARGZ;
            if (n >= 4 && m[0] == 'P' && m[1] == 'K' && m[2] == 3 && m[3] == 4)
                return DXVK_KIND_ZIP;
            if (n >= 4 && m[0] == 0x7f && m[1] == 'E' && m[2] == 'L' && m[3] == 'F')
                return DXVK_KIND_SO;
        } catch (Exception ignored) {
        }
        return fallback;
    }

'''


def patch_sniff(t):
    # Android cambia los puntos por guiones bajos al descargar: dxvk-1.10.3.tar.gz -> dxvk-1_10_3_tar.gz
    t = edit(t, '        if (l.endsWith(".tar.gz") || l.endsWith(".tgz"))\n',
             '        if (l.endsWith(".tar.gz") || l.endsWith(".tgz") || l.endsWith("_tar.gz") || l.endsWith("_tgz")) // '
             + MARK_SNIFF + '\n', "Sniff: nombres con _tar.gz")
    t = edit(t, "    /** ELF a 64 bit per AArch64: l'unico formato che il gioco puo' caricare */\n",
             SNIFF_METHODS + "    /** ELF a 64 bit per AArch64: l'unico formato che il gioco puo' caricare */\n", "Sniff: metodos")
    t = edit(t, "    private String installDxvk(String fileName, InputStream in, int kind) {\n",
             "    private String installDxvk(String fileName, InputStream rawIn, int kind) {\n"
             "        InputStream in = new java.io.BufferedInputStream(rawIn, 65536); // " + MARK_SNIFF + "\n"
             "        kind = sniffDxvkKind(in, kind);\n", "Sniff: installDxvk")
    t = edit(t, r'"(?i)\\.(tar\\.gz|tgz|so|zip)$"', r'"(?i)[._](tar\\.gz|tgz|so|zip)$"', "Sniff: regex del nombre")
    # aviso de solo-DLL
    t = edit(t, "                    String base = name.substring(name.lastIndexOf('/') + 1).toLowerCase(Locale.US);\n",
             "                    String base = name.substring(name.lastIndexOf('/') + 1).toLowerCase(Locale.US);\n"
             '                    if (base.endsWith(".dll") && base.contains("d3d9")) // ' + MARK_SNIFF + '\n'
             "                        mDxvkOnlyWindows = true;\n", "Sniff: aviso DLL en tar")
    t = edit(t, "                        String base = new File(e.getName()).getName().toLowerCase(Locale.US);\n",
             "                        String base = new File(e.getName()).getName().toLowerCase(Locale.US);\n"
             '                        if (base.endsWith(".dll") && base.contains("d3d9")) // ' + MARK_SNIFF + '\n'
             "                            mDxvkOnlyWindows = true;\n", "Sniff: aviso DLL en zip")
    t = edit(t, "        String fileName = uriDisplayName(uri);\n        String name = null;\n",
             "        String fileName = uriDisplayName(uri);\n        String name = null;\n"
             "        mDxvkOnlyWindows = false; // " + MARK_SNIFF + "\n", "Sniff: reset (archivo)")
    t = edit(t, "        final int[] count = { 0 };\n        final String[] last = { null };\n",
             "        final int[] count = { 0 };\n        final String[] last = { null };\n"
             "        mDxvkOnlyWindows = false; // " + MARK_SNIFF + "\n", "Sniff: reset (carpeta)")
    t = edit(t, 'toast("That is not a valid arm64 DXVK library (libdxvk_d3d9.so, or a .zip / .tar.gz that contains it)");',
             'toast(mDxvkOnlyWindows\n'
             '                ? "This archive only has Windows DLLs (d3d9.dll). The game needs an Android arm64 libdxvk_d3d9.so, so official DXVK releases do not work"\n'
             '                : "That is not a valid arm64 DXVK library (libdxvk_d3d9.so, or a .zip / .tar.gz that contains it)");',
             "Sniff: mensaje (archivo)")
    t = edit(t, 'toast("No arm64 DXVK library (.so, .zip or .tar.gz with d3d9 / dxvk in its name) found in that folder");',
             'toast(mDxvkOnlyWindows\n'
             '                ? "Found DXVK archives, but they only have Windows DLLs. The game needs an Android arm64 libdxvk_d3d9.so"\n'
             '                : "No arm64 DXVK library (.so, .zip or .tar.gz with d3d9 / dxvk in its name) found in that folder");',
             "Sniff: mensaje (carpeta)")
    return t


PATCHERS = {"settings": patch_settings, "game": patch_game, "launcher": patch_launcher}


def main():
    root = Path(__file__).resolve().parent
    paths = {k: root / v for k, v in FILES.items()}
    for p in paths.values():
        if not p.is_file():
            die("no encuentro %s. Pon este script en la carpeta raiz del proyecto "
                "(la que tiene CMakeLists.txt y la carpeta android/)." % p.relative_to(root))

    if "--revertir" in sys.argv:
        restored = 0
        for p in paths.values():
            bak = p.with_name(p.name + BAK)          # original sin nada del selector
            tbak = p.with_name(p.name + BAK_TGZ)     # selector sin .tar.gz
            src = bak if bak.is_file() else tbak if tbak.is_file() else None
            if src is not None:
                p.write_bytes(src.read_bytes())
                restored += 1
            for b in (bak, tbak):
                if b.is_file():
                    b.unlink()
        print("Revertido: %d archivo(s) restaurado(s)." % restored)
        return

    texts = {k: p.read_text(encoding="utf-8") for k, p in paths.items()}
    already = [k for k, t in texts.items() if MARK in t]
    if already and len(already) != len(texts):
        die("el proyecto esta a medio parchear (%s ya tiene el selector, otros no). "
            "Ejecuta primero:  python3 agregar_selector_dxvk.py --revertir" % ", ".join(already))

    lt = texts["launcher"]
    if already and MARK_TGZ in lt and MARK_SNIFF in lt:
        print("El selector de DXVK (con .tar.gz y deteccion por contenido) ya esta aplicado. No hago nada.")
        return
    if already:  # selector ya aplicado: se agrega solo lo que falte
        faltan = []
        if MARK_TGZ not in lt:
            lt = patch_targz(lt)
            faltan.append(".tar.gz")
        if MARK_SNIFF not in lt:
            lt = patch_sniff(lt)  # si algo falla, sale sin escribir nada
            faltan.append("deteccion por contenido")
        print("El selector de DXVK ya estaba aplicado: agrego solo " + " + ".join(faltan) + ".")
        new = {"launcher": lt}
        baksuffix = BAK_TGZ
    else:  # proyecto limpio: todo
        new = {k: PATCHERS[k](t) for k, t in texts.items()}
        new["launcher"] = patch_sniff(patch_targz(new["launcher"]))
        baksuffix = BAK

    for k, text in new.items():
        p = paths[k]
        bak = p.with_name(p.name + baksuffix)
        if not bak.exists():
            bak.write_bytes(p.read_bytes())
        with open(p, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        print("  modificado: %s" % p.relative_to(root))

    print("\nListo. En la app: Settings > graficos > seccion DXVK (acepta .so, .zip, .tar.gz y .tgz).")
    print("Copias de seguridad: *%s (para deshacer: --revertir)." % baksuffix)
    print("Siguiente paso: ./iniciar_workflow.sh para compilar el APK en GitHub Actions.")

if __name__ == "__main__":
    main()

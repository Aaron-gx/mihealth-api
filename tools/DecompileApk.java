/* Offline, resumable JADX export. The target APK is never executed.
 * Compile/run with the separately supplied JADX headless 0.7.1 all.jar.
 * Use -Djava.io.tmpdir=<D-drive path> and an explicit JVM heap limit.
 */
import jadx.api.JadxArgs;
import jadx.api.JadxDecompiler;
import jadx.api.JavaClass;
import jadx.api.impl.NoOpCodeCache;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import java.io.*;

public final class DecompileApk {
    static String quote(String s) {
        StringBuilder b = new StringBuilder("\"");
        for (char c : s.toCharArray()) {
            switch (c) {
                case '\\': b.append("\\\\"); break;
                case '"': b.append("\\\""); break;
                case '\n': b.append("\\n"); break;
                case '\r': b.append("\\r"); break;
                case '\t': b.append("\\t"); break;
                default: if (c < 32) b.append(String.format("\\u%04x", (int)c)); else b.append(c);
            }
        }
        return b.append('"').toString();
    }
    static String sha(byte[] b) throws Exception {
        return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(b));
    }
    static int priority(JavaClass c) {
        String n = c.getRawName().toLowerCase(Locale.ROOT);
        if (n.contains("apiservice") || n.contains("cloudinterceptor") || n.contains("cloud.bean")
                || n.contains("cloud.param") || n.contains("latestfitness") || n.contains("genfds")) return 0;
        if (n.contains("device") || n.contains("bluetooth") || n.contains("watchface")
                || n.contains("dial") || n.contains("firmware") || n.contains("ota")
                || n.contains("route") || n.contains("schema") || n.contains("protocol")) return 1;
        if (n.startsWith("com.xiaomi.") || n.startsWith("com.mi.")) return 2;
        return 3;
    }
    public static void main(String[] a) throws Exception {
        if (a.length < 2) throw new IllegalArgumentException("APK output-directory [class-name-substring|_ALL_] [new-class-limit]");
        int limit = a.length > 3 ? Integer.parseInt(a[3]) : Integer.MAX_VALUE;
        if (limit < 1) throw new IllegalArgumentException("new-class-limit must be positive");
        Path apk = Path.of(a[0]).toAbsolutePath();
        Path out = Path.of(a[1]).toAbsolutePath();
        Files.createDirectories(out);
        JadxArgs args = new JadxArgs();
        args.setInputFile(apk.toFile());
        args.setOutDir(out.toFile());
        args.setThreadsCount(1);
        args.setSkipResources(true);
        args.setDeobfuscationOn(false);
        args.setShowInconsistentCode(true);
        args.setInlineAnonymousClasses(false);
        args.setInlineMethods(false);
        args.setAllowInlineKotlinLambda(false);
        args.setCodeCache(NoOpCodeCache.INSTANCE);
        long began = System.currentTimeMillis();
        try (JadxDecompiler jadx = new JadxDecompiler(args)) {
            jadx.load();
            List<JavaClass> classes = new ArrayList<>(jadx.getClasses());
            classes.sort(Comparator.comparingInt(DecompileApk::priority).thenComparing(JavaClass::getRawName));
            int all = jadx.getClassesWithInners().size(), done = 0, failed = 0, fallback = 0, cached = 0, fresh = 0;
            boolean finished = true;
            System.out.printf("Loaded %d top-level / %d including inner classes; JADX %s%n", classes.size(), all, JadxDecompiler.getVersion());
            try (BufferedWriter inventory = Files.newBufferedWriter(out.resolve("all-source-classes.jsonl"), StandardCharsets.UTF_8)) {
                for (JavaClass cls : classes) {
                    String name = cls.getRawName(), id = sha(name.getBytes(StandardCharsets.UTF_8));
                    inventory.write("{\"class\":" + quote(name) + ",\"source\":"
                            + quote("sources/" + id.substring(0,2) + "/" + id + ".java") + "}");
                    inventory.newLine();
                }
            }
            Set<String> exportedNames = new HashSet<>();
            for (JavaClass cls : classes) exportedNames.add(cls.getRawName());
            try (BufferedWriter owners = Files.newBufferedWriter(out.resolve("class-source-owners.jsonl"), StandardCharsets.UTF_8)) {
                for (JavaClass cls : jadx.getClassesWithInners()) {
                    JavaClass owner = cls;
                    if (!exportedNames.contains(owner.getRawName())) owner = cls.getCodeParent();
                    if (!exportedNames.contains(owner.getRawName())) owner = cls.getTopParentClass();
                    owners.write("{\"class\":" + quote(cls.getRawName()) + ",\"source_owner\":"
                            + quote(owner.getRawName()) + ",\"owner_is_exported\":"
                            + exportedNames.contains(owner.getRawName()) + "}");
                    owners.newLine();
                }
            }
            String indexName = "sources-batch-" + began + ".jsonl";
            try (BufferedWriter index = Files.newBufferedWriter(out.resolve(indexName), StandardCharsets.UTF_8)) {
                for (JavaClass cls : classes) {
                    String name = cls.getRawName();
                    if (a.length > 2 && !a[2].equals("_ALL_") && !name.contains(a[2])) continue;
                    String id = sha(name.getBytes(StandardCharsets.UTF_8));
                    String rel = "sources/" + id.substring(0,2) + "/" + id + ".java";
                    Path path = out.resolve(rel);
                    if (Files.isRegularFile(path) && Files.size(path) > 0) { cached++; continue; }
                    if (fresh >= limit) { finished = false; break; }
                    Files.createDirectories(path.getParent());
                    Files.writeString(out.resolve("current-class.txt"), name, StandardCharsets.UTF_8);
                    String record;
                    try {
                        String code = Files.isRegularFile(path) && Files.size(path) > 0
                                ? Files.readString(path) : cls.getCode();
                        if (code.isBlank()) throw new IOException("JADX returned empty source");
                        Files.writeString(path, code, StandardCharsets.UTF_8);
                        boolean stub = code.contains("Method not decompiled") || code.contains("JADX ERROR")
                                || code.contains("method dump skipped");
                        String smaliRel = "";
                        if (stub) {
                            fallback++;
                            smaliRel = rel.replace(".java", ".smali");
                            String smali = cls.getSmali();
                            Files.writeString(out.resolve(smaliRel), smali, StandardCharsets.UTF_8);
                        }
                        record = "{\"class\":" + quote(name) + ",\"source\":" + quote(rel)
                                + ",\"sha256\":" + quote(sha(code.getBytes(StandardCharsets.UTF_8)))
                                + ",\"has_decompiler_errors\":" + stub + ",\"smali\":" + quote(smaliRel) + "}";
                        done++;
                        fresh++;
                    } catch (Exception e) {
                        try {
                            String smali = cls.getSmali();
                            if (smali == null || smali.isBlank()) throw new IOException("No smali fallback");
                            String smaliRel = rel.replace(".java", ".smali");
                            Files.writeString(out.resolve(smaliRel), smali, StandardCharsets.UTF_8);
                            String note = "// JADX ERROR: Java source unavailable; see adjacent .smali.\n"
                                    + "// Original class: " + name.replace('\n', ' ') + "\n";
                            Files.writeString(path, note, StandardCharsets.UTF_8);
                            record = "{\"class\":" + quote(name) + ",\"source\":" + quote(rel)
                                    + ",\"java_unavailable\":true,\"has_decompiler_errors\":true,\"smali\":"
                                    + quote(smaliRel) + ",\"diagnostic\":" + quote(e.toString()) + "}";
                            done++; fresh++; fallback++;
                        } catch (Exception fallbackError) {
                            failed++;
                            record = "{\"class\":" + quote(name) + ",\"error\":" + quote(e.toString())
                                    + ",\"fallback_error\":" + quote(fallbackError.toString()) + "}";
                        }
                    } finally {
                        cls.unload();
                    }
                    index.write(record); index.newLine(); index.flush();
                    if ((done + failed) % 200 == 0) {
                        index.flush();
                        System.out.printf("Exported %d failed %d fallback %d / %d (%.1fs)%n", done, failed, fallback,
                                classes.size(), (System.currentTimeMillis()-began)/1000.0);
                    }
                }
            }
            String summary = "{\"apk\":" + quote(apk.toString()) + ",\"jadx_version\":" + quote(JadxDecompiler.getVersion())
                    + ",\"top_level_classes\":" + classes.size() + ",\"classes_with_inners\":" + all
                    + ",\"exported\":" + done + ",\"failed\":" + failed + ",\"fallback_classes\":" + fallback
                    + ",\"cached\":" + cached + ",\"finished\":" + finished
                    + ",\"jadx_errors\":" + jadx.getErrorsCount() + ",\"elapsed_seconds\":"
                    + ((System.currentTimeMillis()-began)/1000.0) + ",\"target_executed\":false}";
            Files.writeString(out.resolve("summary.json"), summary, StandardCharsets.UTF_8);
            System.out.println(summary);
            if (failed > 0) System.exit(2);
        }
    }
}

// Offline direct-Ghidra fallback export; never executes the input program.
// @category MiHealth
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.io.*;
import java.util.*;

public class native_Export extends GhidraScript {
    private String q(String s) {
        StringBuilder b=new StringBuilder("\"");
        for(char c:s.toCharArray()) {
            if(c=='"')b.append("\\\""); else if(c=='\\')b.append("\\\\");
            else if(c=='\n')b.append("\\n"); else if(c=='\r')b.append("\\r");
            else if(c=='\t')b.append("\\t"); else if(c<32)b.append(String.format("\\u%04x",(int)c)); else b.append(c);
        }
        return b.append('"').toString();
    }
    public void run() throws Exception {
        Path out=Path.of(getScriptArgs()[0]);Files.createDirectories(out);
        String stem=currentProgram.getName();
        DecompInterface decomp=new DecompInterface();decomp.openProgram(currentProgram);
        int total=0,ok=0,failed=0,warnings=0,thunks=0;
        try(BufferedWriter idx=Files.newBufferedWriter(out.resolve(stem+".functions.jsonl"),StandardCharsets.UTF_8);
            BufferedWriter c=Files.newBufferedWriter(out.resolve(stem+".c"),StandardCharsets.UTF_8);
            BufferedWriter asm=Files.newBufferedWriter(out.resolve(stem+".asm"),StandardCharsets.UTF_8)) {
            for(Function f:currentProgram.getFunctionManager().getFunctions(true)) {
                if(monitor.isCancelled())break;
                var block=currentProgram.getMemory().getBlock(f.getEntryPoint());
                if(f.isExternal() || block==null || !block.isInitialized())continue;total++;
                if(f.isThunk())thunks++;
                DecompileResults result=decomp.decompileFunction(f,20,monitor);
                String code=result.decompileCompleted()&&result.getDecompiledFunction()!=null?result.getDecompiledFunction().getC():"";
                boolean complete=!code.isEmpty();if(complete)ok++;else failed++;
                boolean warning=code.contains("WARNING:");if(warning)warnings++;
                String json="{\"name\":"+q(f.getName())+",\"entry\":"+q(f.getEntryPoint().toString())+",\"body_bytes\":"+f.getBody().getNumAddresses()+",\"decompiled\":"+complete+",\"is_thunk\":"+f.isThunk()+",\"has_decompiler_warnings\":"+warning+",\"error\":"+q(result.getErrorMessage())+",\"calls\":[";
                boolean first=true;for(Function called:f.getCalledFunctions(monitor)) {if(!first)json+=",";first=false;json+=q(called.getName()+"@"+called.getEntryPoint());}
                idx.write(json+"]}\n");
                c.write("\n/* "+f.getName()+" @ "+f.getEntryPoint()+" */\n"+code+"\n");
                asm.write("\n; "+f.getName()+" @ "+f.getEntryPoint()+"\n");
                for(Instruction ins:currentProgram.getListing().getInstructions(f.getBody(),true)) asm.write(ins.getAddress()+" "+ins.toString()+"\n");
                if(total%50==0){idx.flush();c.flush();asm.flush();println("Exported "+total+" native functions");}
            }
        } finally {decomp.dispose();}
        try(BufferedWriter globals=Files.newBufferedWriter(out.resolve(stem+".globals.jsonl"),StandardCharsets.UTF_8)) {
            for(Symbol s:currentProgram.getSymbolTable().getAllSymbols(true)) {
                String name=s.getName();
                if(!name.matches("(?i).*(curve|base_order|base_point|ecc_|secp|aes|crc).*"))continue;
                byte[] bytes=new byte[96];int n;
                try{n=currentProgram.getMemory().getBytes(s.getAddress(),bytes);}catch(Exception e){continue;}
                StringBuilder hex=new StringBuilder();for(int i=0;i<n;i++)hex.append(String.format("%02x",bytes[i]&255));
                globals.write("{\"name\":"+q(name)+",\"address\":"+q(s.getAddress().toString())+",\"next_96_bytes\":"+q(hex.toString())+"}\n");
            }
        }
        Files.writeString(out.resolve(stem+".summary.json"),"{\"provider\":\"direct-ghidra-fallback\",\"program\":"+q(stem)+",\"sha256\":"+q(currentProgram.getExecutableSHA256())+",\"language\":"+q(currentProgram.getLanguageID().toString())+",\"image_base\":"+q(currentProgram.getImageBase().toString())+",\"functions\":"+total+",\"decompiled\":"+ok+",\"failed\":"+failed+",\"thunks\":"+thunks+",\"warning_functions\":"+warnings+",\"target_executed\":false}",StandardCharsets.UTF_8);
        println("Native export complete: "+total+" functions, "+failed+" failures");
    }
}

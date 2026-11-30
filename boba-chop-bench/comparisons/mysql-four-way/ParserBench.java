import java.lang.management.*;
import java.nio.file.*;
import java.util.*;
import com.alibaba.druid.DbType;
import com.alibaba.druid.sql.SQLUtils;
import io.github.susongyan.bobachop.api.BobaChop;
import io.github.susongyan.bobachop.bench.spec.*;
import net.sf.jsqlparser.parser.CCJSqlParserUtil;
import org.antlr.v4.runtime.*;

public class ParserBench {
 static volatile Object sink;
 static final IdentityHashMap<String,Boolean> jsqlComplex=new IdentityHashMap<>();
 static Object jsql(String sql, boolean complex) throws Exception {
  return CCJSqlParserUtil.newParser(sql).withBackslashEscapeCharacter(true).withAllowComplexParsing(complex).Statement();
 }
 static void setJsqlModes(Map<String,String[]> shapes) throws Exception {
  for(Map.Entry<String,String[]> e:shapes.entrySet()){
   int n=0;
   for(String q:e.getValue()){
    try {jsql(q,false); jsqlComplex.put(q,false);}
    catch(net.sf.jsqlparser.parser.ParseException ex){jsql(q,true); jsqlComplex.put(q,true); n++;}
   }
   System.err.printf("JSqlParser complex-only: %s %d/%d%n",e.getKey(),n,e.getValue().length);
  }
 }
 static final class Errors extends BaseErrorListener {
  int count;
  @Override public void syntaxError(Recognizer<?,?> r, Object sym, int line, int col, String msg, RecognitionException e) {count++;}
 }
 static Object parse(String engine,String sql) throws Exception {
  switch(engine){
    case "chop": return BobaChop.parse(sql);
    case "druid": return SQLUtils.parseSingleStatement(sql,DbType.mysql);
    case "jsql": return jsql(sql,Boolean.TRUE.equals(jsqlComplex.get(sql)));
    case "antlr":
     Errors err=new Errors();
     BobaChopSpecLexer l=new BobaChopSpecLexer(CharStreams.fromString(sql));
     l.removeErrorListeners();l.addErrorListener(err);
     BobaChopSpecParser p=new BobaChopSpecParser(new CommonTokenStream(l));
     p.removeErrorListeners();p.addErrorListener(err);
     Object tree=p.root();
     if(err.count!=0) throw new IllegalArgumentException("ANTLR rejected");
     return tree;
    default: throw new IllegalArgumentException(engine);
  }
 }
 static Map<String,String[]> shapes(String dir) throws Exception {
  Map<String,String[]> m=new LinkedHashMap<>();
  m.put("SELECT",new String[]{"SELECT id, user_id, amount FROM t_order WHERE id = 42"});
  m.put("JOIN",new String[]{"SELECT o.id, u.name FROM t_order o JOIN t_user u ON o.user_id = u.id WHERE o.status = 'PAID' ORDER BY o.id DESC LIMIT 10"});
  m.put("Derived",new String[]{"SELECT d.uid FROM (SELECT user_id AS uid, COUNT(*) AS c FROM t_order GROUP BY user_id HAVING c > 3) d WHERE d.uid IN (SELECT id FROM t_vip)"});
  m.put("UPDATE",new String[]{"UPDATE t_order SET status = 'DONE', retry = retry + 1 WHERE id = 42"});
  for(int n:new int[]{100,1000}){
   StringJoiner in=new StringJoiner(", ","SELECT id FROM t_order WHERE status IN (",")");
   StringJoiner ins=new StringJoiner(", ","INSERT INTO t_bench (id, a, b, c) VALUES ","");
   for(int i=0;i<n;i++){in.add("'s"+i+"'");ins.add("("+i+", 'a"+i+"', "+(i*1.5)+", 'remark-"+i+"')");}
   m.put("IN"+n,new String[]{in.toString()});
   m.put("INSERT"+n,new String[]{ins.toString()});
  }
  List<String> mix=new ArrayList<>();
  int input=0;
  for(String file:new String[]{"select-v1.txt","dml-v1.txt"})for(String raw:Files.readAllLines(Paths.get(dir,file))) {
   String q=raw.trim(); if(q.isEmpty()||q.startsWith("--"))continue;
   if(q.endsWith(";"))q=q.substring(0,q.length()-1);
   input++; if(q.contains("amount <=> 0"))continue; mix.add(q);
  }
  if(input!=66 || mix.size()!=65)throw new IllegalStateException("expected 65/66 shared corpus");
  Collections.shuffle(mix,new Random(17));
  m.put("MIX65",mix.toArray(new String[0]));
  return m;
 }
 static int step(int i,int len){return i+1==len?0:i+1;}
 static long gc(){long x=0;for(GarbageCollectorMXBean b:ManagementFactory.getGarbageCollectorMXBeans())x+=Math.max(0,b.getCollectionCount());return x;}
 static long pct(long[] a,int n,double p){return a[(int)Math.ceil(n*p)-1];}
 public static void main(String[] a) throws Exception {
  String engine=a[0]; int round=Integer.parseInt(a[1]);
  Map<String,String[]> map=shapes(a[2]);
  if(engine.equals("jsql") || engine.equals("check"))setJsqlModes(map);
  if(engine.equals("check")){
   for(String e:new String[]{"chop","druid","jsql","antlr"})for(Map.Entry<String,String[]> ent:map.entrySet())for(String sql:ent.getValue())
    try {if(parse(e,sql)==null)throw new IllegalStateException("null");}
    catch(Exception ex){ throw new IllegalStateException(e+" "+ent.getKey()+" "+sql,ex);}
   System.out.println("All engines passed common-input preflight: 8 fixed shapes and 65 corpus statements");
   return;
  }
  long warmMs=Long.parseLong(a[3]), measureMs=Long.parseLong(a[4]);
  com.sun.management.ThreadMXBean bean=(com.sun.management.ThreadMXBean)ManagementFactory.getThreadMXBean();
  if(!bean.isThreadAllocatedMemorySupported())throw new IllegalStateException("allocation unavailable");
  bean.setThreadAllocatedMemoryEnabled(true);
  long tid=Thread.currentThread().getId();
  List<String> keys=new ArrayList<>(map.keySet());
  Collections.rotate(keys,-(round-1)*3);
  long[] ns=new long[2_000_000];
  String[] mix=map.get("MIX65"); int k=0;
  long initial=System.nanoTime()+Long.parseLong(a[5])*1_000_000;
  do {sink=parse(engine,mix[k]);k=step(k,mix.length);}while(System.nanoTime()<initial);
  for(String key:keys){
   String[] seq=map.get(key);
   long end=System.nanoTime()+warmMs*1_000_000;
   int i=0, nw=0;
   do {sink=parse(engine,seq[i]);i=step(i,seq.length);nw++;}while(System.nanoTime()<end);
   long g0=gc(), before=bean.getThreadAllocatedBytes(tid), start=System.nanoTime();
   end=start+measureMs*1_000_000;
   i=0; int n=0;
   long t=start;
   do {
    long a0=System.nanoTime();
    sink=parse(engine,seq[i]);
    t=System.nanoTime();
    ns[n++]=t-a0;
    i=step(i,seq.length);
   }while(n<ns.length && (t<end || (n<1000 && t<start+4_000_000_000L)));
   long after=bean.getThreadAllocatedBytes(tid), collections=gc()-g0;
   Arrays.sort(ns,0,n);
   System.out.printf(Locale.ROOT,"%d,%s,%s,%d,%d,%d,%d,%d,%.3f,%d,%d%n",
     round,engine,key,nw,n,pct(ns,n,.50),pct(ns,n,.95),pct(ns,n,.99),(after-before)/(double)n,collections,t-start);
  }
 }
}

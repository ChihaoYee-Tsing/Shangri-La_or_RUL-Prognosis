package cn.iocoder.yudao.module.phm.service.rul.model;

import org.springframework.stereotype.Component;
import java.util.*;

/** SIR filter with accumulated log weights and weighted physical-time first passage.
 * Noise parameters are in the time/value units supplied by the caller.
 * Default future drift is constant; sigmaMu>0 enables a discretized drift random walk.
 * Intervals are conditional model intervals, not externally calibrated coverage promises.
 */
@Component
public class ParticleFilterModel implements RulModel {
    public static final String CODE_PF="PF";
    public static final int DEFAULT_PARTICLE_COUNT=500;
    public static final double DEFAULT_PROCESS_SIGMA=0.01;
    public static final double DEFAULT_DRIFT_SIGMA=0;
    public static final double DEFAULT_OBSERVATION_SIGMA=0.01;
    public static final double DEFAULT_RESAMPLE_THRESHOLD=0.5;
    private final int particleCount;
    public ParticleFilterModel(){this(500);}
    public ParticleFilterModel(int n){particleCount=n<10?500:n;}
    public String getModelCode(){return CODE_PF;}
    public String getModelName(){return "粒子滤波";}
    public Fit fit(AlgoSeries s){Fit f=WienerProcessModel.linear().fit(s);f.setModelCode(CODE_PF);return f;}
    private static double param(Map<String,Object> p,String key,double d){
        Object v=p.get(key); double x=v==null?d:Double.parseDouble(v.toString());
        if(!Double.isFinite(x))throw new IllegalArgumentException(key+"须为有限值");return x;
    }
    /** log posterior = log prior + log likelihood; no uniform reset on underflow. */
    public static double[] updateWeights(double[] prior,double[] particles,double observation,double sd){
        if(prior.length!=particles.length || prior.length==0 || !(sd>0) || !Double.isFinite(sd))
            throw new IllegalArgumentException("无效粒子权重输入");
        double[] logs=new double[prior.length]; double max=Double.NEGATIVE_INFINITY;
        for(int i=0;i<logs.length;i++){
            if(prior[i]<0 || !Double.isFinite(prior[i]))throw new IllegalArgumentException("非法先验权重");
            double z=(observation-particles[i])/sd;
            logs[i]=prior[i]>0?Math.log(prior[i])-0.5*z*z:Double.NEGATIVE_INFINITY;
            max=Math.max(max,logs[i]);
        }
        if(!Double.isFinite(max))throw new IllegalArgumentException("粒子似然全部退化，需调整观测模型");
        double sum=0; for(int i=0;i<logs.length;i++){logs[i]=Math.exp(logs[i]-max);sum+=logs[i];}
        for(int i=0;i<logs.length;i++)logs[i]/=sum;
        return logs;
    }
    public Predict predict(PredictRequest r){
        RulValidation.request(r);
        AlgoSeries s=r.getSeries(); double[] t=s.getTime(),x=s.getValue();int n=x.length;
        Map<String,Object> p=r.getParams()==null?Collections.emptyMap():r.getParams();
        int count=(int)param(p,"particleCount",particleCount);
        if(count<10 || count>20000)throw new IllegalArgumentException("粒子数须在10到20000之间");
        double[] dt=new double[n-1];for(int k=1;k<n;k++)dt[k-1]=t[k]-t[k-1];
        double ref=RulMath.quantile(dt,0.5),span=t[n-1]-t[0];
        Fit f=fit(s); double mu=f.getMu();
        if(mu<=0 && x[n-1]<r.getThreshold())throw new IllegalArgumentException("RUL不可估计：无正退化漂移");
        double sigma=param(p,"sigma",f.getSigma());
        double sigmaMu=param(p,"sigmaMu",0);
        double valueScale=Math.max(Math.abs(r.getThreshold()-x[0]),Math.abs(x[n-1]-x[0]));
        double obs=param(p,"sigmaObs",Math.max(sigma*Math.sqrt(ref)*0.25,Math.max(valueScale*1e-6,1e-12)));
        double muSd=param(p,"driftInitSigma",sigma/Math.sqrt(span));
        double step=param(p,"predictionStep",ref);
        if(sigma<0 || sigmaMu<0 || obs<=0 || muSd<0 || step<=0)throw new IllegalArgumentException("噪声参数和步长非法");
        Random rnd=new Random((long)param(p,"seed",20261025));
        double[] px=new double[count],pmu=new double[count],pw=new double[count];Arrays.fill(pw,1.0/count);
        for(int i=0;i<count;i++){px[i]=x[0]+obs*rnd.nextGaussian();pmu[i]=mu+muSd*rnd.nextGaussian();}
        int resamples=0;
        for(int k=1;k<n;k++){
            double h=dt[k-1];
            for(int i=0;i<count;i++){
                px[i]+=pmu[i]*h+sigma*Math.sqrt(h)*rnd.nextGaussian();
                pmu[i]+=sigmaMu*Math.sqrt(h)*rnd.nextGaussian();
            }
            pw=updateWeights(pw,px,x[k],obs);
            double w2=0;for(double w:pw)w2+=w*w;
            if(1.0/w2<count*0.5){resample(px,pmu,pw,rnd);resamples++;}
        }
        double[] times=new double[count];double censored=0;
        int maxSteps=(int)param(p,"maxPredictSteps",20000);
        if(maxSteps<1 || maxSteps>1000000)throw new IllegalArgumentException("非法最大外推步数");
        for(int i=0;i<count;i++){
            double d=r.getThreshold()-px[i],rate=pmu[i];
            if(x[n-1]>=r.getThreshold() || d<=0){times[i]=0;continue;}
            double time=Double.POSITIVE_INFINITY;
            if(sigmaMu==0){
                if(sigma==0){if(rate>0)time=d/rate;}
                else if(rate==0){double z=rnd.nextGaussian();time=d*d/(sigma*sigma*z*z);}
                else if(rate>0 || rnd.nextDouble()<Math.exp(2*rate*d/(sigma*sigma))){
                    time=RulMath.sampleInvGauss(d/Math.abs(rate),d*d/(sigma*sigma),rnd);
                }
            } else {
                double xi=px[i],mi=rate;
                for(int k=0;k<maxSteps;k++){
                    double old=xi;xi+=mi*step+sigma*Math.sqrt(step)*rnd.nextGaussian();
                    mi+=sigmaMu*Math.sqrt(step)*rnd.nextGaussian();
                    if(xi>=r.getThreshold()) {time=(k+(r.getThreshold()-old)/(xi-old))*step;break;}
                }
            }
            if(!Double.isFinite(time)){censored+=pw[i];times[i]=Double.MAX_VALUE;}
            else times[i]=time;
        }
        if(censored> (1-r.getConfidence())/2)
            throw new IllegalArgumentException("RUL区间不可估计：未首达粒子权重="+censored);
        Predict out=new Predict(); out.setRulUnit(s.getUnit()==null?"DAY":s.getUnit());
        out.setHistoryTime(t);out.setHistoryValue(x);out.setCurrentValue(x[n-1]);out.setThreshold(r.getThreshold());out.setConfidence(r.getConfidence());
        Map<String,Double> pct=new LinkedHashMap<>();
        double[] ps={.05,.25,.5,.75,.95};String[] keys={"p05","p25","p50","p75","p95"};
        for(int k=0;k<ps.length;k++)pct.put(keys[k],quantile(times,pw,ps[k]));
        out.setPercentiles(pct);out.setRulValue(pct.get("p50"));
        out.setRulLower(quantile(times,pw,(1-r.getConfidence())/2));
        out.setRulUpper(quantile(times,pw,(1+r.getConfidence())/2));
        Map<String,Object> audit=new LinkedHashMap<>();audit.put("particleCount",count);audit.put("sigmaProcess",sigma);
        audit.put("sigmaObs",obs);audit.put("sigmaDrift",sigmaMu);audit.put("resampledTimes",resamples);
        audit.put("unreachedWeight",censored);audit.put("predictionStep",step);audit.put("pointEstimator","WEIGHTED_MEDIAN_PHYSICAL");
        audit.put("intervalScope","conditional empirical-Bayes; not calibrated");out.setParams(audit);
        out.setMetrics(new LinkedHashMap<>()); // 不用退化量拟合残差冒充RUL时间误差。
        out.setRemark("累计先验权重；加权首达时间中位数；区间未经过独立设备校准");
        int steps=100;double[] pt=new double[steps+1],mean=new double[steps+1],lo=new double[steps+1],hi=new double[steps+1];
        double[] future=px.clone(),drift=pmu.clone();
        for(int k=0;k<=steps;k++){
            pt[k]=t[n-1]+k*step;
            for(int i=0;i<count;i++)mean[k]+=pw[i]*future[i];
            lo[k]=RulMath.weightedQuantile(future,pw,(1-r.getConfidence())/2);
            hi[k]=RulMath.weightedQuantile(future,pw,(1+r.getConfidence())/2);
            for(int i=0;i<count;i++){future[i]+=drift[i]*step+sigma*Math.sqrt(step)*rnd.nextGaussian();drift[i]+=sigmaMu*Math.sqrt(step)*rnd.nextGaussian();}
        }
        out.setPredictTime(pt);out.setPredictMean(mean);out.setPredictLower(lo);out.setPredictUpper(hi);out.setHorizonSteps(steps);return out;
    }
    private static double quantile(double[] v,double[] w,double p){
        double q=RulMath.weightedQuantile(v,w,p);
        if(q==Double.MAX_VALUE)throw new IllegalArgumentException("所需分位数位于未首达尾部");return q;
    }
    private static void resample(double[] x,double[] m,double[] w,Random rnd){
        int n=x.length,j=0;double[] xx=x.clone(),mm=m.clone();double acc=w[0],u=rnd.nextDouble()/n;
        for(int i=0;i<n;i++){double target=u+(double)i/n;while(j<n-1 && acc<target)acc+=w[++j];x[i]=xx[j];m[i]=mm[j];}
        Arrays.fill(w,1.0/n);
    }
}

package cn.iocoder.yudao.module.phm.service.rul.model;
/** Shared production/offline scalar routing. No data-dependent 'physical' caps. */
public final class RulFusionPolicy {
    private RulFusionPolicy(){}
    public record Decision(double value,double weight,double divergence,String mode){}
    public static Decision decide(double j,double p,double weight,boolean validated){
        boolean jOk=Double.isFinite(j)&&j>=0,pOk=Double.isFinite(p)&&p>=0;
        if(!jOk&&!pOk)throw new IllegalArgumentException("两条预测线均不可估计");
        if(!jOk)return new Decision(p,0,0,"PYTHON_ONLY");
        if(!pOk)return new Decision(j,1,0,"JAVA_ONLY");
        if(!validated)return new Decision(j,1,Math.abs(j-p)/Math.max(Math.max(j,p),1e-12),"JAVA_ONLY");
        double w=Math.max(.2,Math.min(.8,weight));
        double d=Math.abs(j-p)/Math.max(Math.max(j,p),1e-12);
        if(d>.6)return w<.5?new Decision(p,0,d,"DUAL_DIVERGENT"):new Decision(j,1,d,"DUAL_DIVERGENT");
        return new Decision(w*j+(1-w)*p,w,d,"DUAL");
    }
}

import com.dynasty.client.character.DynastyCharacterModel;
import java.util.Locale;
import net.minecraft.world.entity.WalkAnimationState;

/** Synthetic stationary hurt event using the vanilla speed setter and actual GUARD pose. */
final class T35StationaryHurt {
    public static void main(String[] args) {
        var walk = new WalkAnimationState();
        var model = new DynastyCharacterModel<>(DynastyCharacterModel.Role.GUARD);
        var hip = model.root.children.stream().filter(j -> j.name.equals("pelvis")).findFirst().orElseThrow();
        var thigh = hip.children.stream().filter(j -> j.name.equals("right_thigh")).findFirst().orElseThrow();
        System.out.println("tick,partial,raw_amount,model_amount,phase,right_thigh_rx");
        for (int tick = -1; tick <= 14; tick++) {
            if (tick == 0) walk.setSpeed(1.5f);
            if (tick > 0) walk.update(0, .4f);
            for (float partial : new float[] {0, .5f, 1}) {
                float raw = walk.speed(partial);
                float amount = Math.min(1, raw);
                float phase = walk.position(partial);
                model.pose(phase, amount, 40 + tick + partial, 0, 0, 0,
                        tick < 0 ? 0 : Math.max(0, 10 - tick), 0, 0, 0, false);
                System.out.printf(Locale.ROOT, "%d,%.1f,%.8f,%.8f,%.8f,%.8f%n",
                        tick, partial, raw, amount, phase, thigh.rx);
            }
        }
    }
}

import com.dynasty.client.character.DynastyCharacterModel;
import java.util.Locale;
import net.minecraft.world.entity.WalkAnimationState;

/** Windowless pose probe. No entity, renderer, networking or game bootstrap. */
final class T35WalkSettle {
    public static void main(String[] args) {
        System.out.println("case,tick,client_xz_delta,partial,walk_amount,walk_phase,left_thigh_rx,right_thigh_rx,crossbow");
        probe("abrupt_stop", new float[0], false);
        probe("taper_stop", new float[] {.12f, .08f, .04f, .02f}, false);
        probe("injected_client_tail", new float[] {.06f, .06f, .06f}, false);
        probe("abrupt_stop_crossbow", new float[0], true);
    }

    private static void probe(String name, float[] tail, boolean crossbow) {
        var model = new DynastyCharacterModel<>(DynastyCharacterModel.Role.GUARD);
        var walk = new WalkAnimationState();
        var left = find(model.root, "left_thigh");
        var right = find(model.root, "right_thigh");
        for (int n = 0; n < 40; n++) update(walk, .16f);
        for (int i = 0; i < tail.length + 15; i++) {
            float travel = i < tail.length ? tail[i] : 0;
            float previous = walk.speed();
            update(walk, travel);
            if (travel == 0 && Math.abs(walk.speed() - previous * .6f) > .000001f)
                throw new AssertionError("Unexpected zero-displacement decay");
            for (float partial : new float[] {0, .5f, 1}) {
                float amount = Math.min(walk.speed(partial), 1);
                float phase = walk.position(partial);
                model.pose(phase, amount, i + partial, 0, 0, 0, 0, 0, 0, 0, false);
                if (crossbow) model.poseHeldCrossbow();
                float upperBound = .576f * amount + .000001f;
                if (Math.abs(left.rx + .07f) > upperBound || Math.abs(right.rx + .07f) > upperBound)
                    throw new AssertionError("Unexpected thigh travel");
                System.out.printf(Locale.ROOT, "%s,%d,%.5f,%.1f,%.8f,%.8f,%.8f,%.8f,%s%n",
                        name, i, travel, partial, amount, phase, left.rx, right.rx, crossbow);
            }
        }
    }

    private static void update(WalkAnimationState walk, float displacement) {
        walk.update(Math.min(displacement * 4, 1), .4f);
    }

    private static DynastyCharacterModel.Joint find(DynastyCharacterModel.Joint node, String key) {
        if (node.name.equals(key)) return node;
        for (var child : node.children) {
            var candidate = find(child, key);
            if (candidate != null) return candidate;
        }
        return null;
    }
}

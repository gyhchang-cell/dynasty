import com.dynasty.client.character.DynastyCharacterModel;
import com.mojang.blaze3d.vertex.PoseStack;
import com.mojang.math.Axis;
import java.util.Locale;
import net.minecraft.world.entity.WalkAnimationState;
import org.joml.Vector3f;

/** Explicit injected trajectories through the real GUARD model and walk-state class. */
final class T35TurnReturn {
    public static void main(String[] args) {
        System.out.println("case,tick,input_xz_delta,input_body_yaw,input_relative_head_yaw,input_hurt,input_swing,walk_amount,walk_phase,left_knee_rx,right_knee_rx,main_grip_x,main_grip_y,main_grip_z");
        sample("guard_look_only", 0, false);
        sample("front_return", 1, true);
        sample("rear_return", -1, false);
    }

    private static void sample(String name, int turnSign, boolean swordSwing) {
        var model = new DynastyCharacterModel<>(DynastyCharacterModel.Role.GUARD);
        var walk = new WalkAnimationState();
        var left = find(model.root, "left_knee");
        var right = find(model.root, "right_knee");
        float[] path = {.06f, .12f, .17f, .16f, .10f, .06f, .03f};
        for (int tick = -2; tick <= 25; tick++) {
            float yaw = turnSign * 90 * Math.min(1, Math.max(0, tick - 1) / 7f);
            float head = turnSign == 0 && tick >= 2 && tick < 9 ? 32 : 0;
            float hurt = turnSign != 0 && tick >= 1 ? Math.max(0, 11 - tick) : 0;
            float swing = swordSwing && tick >= 1 && tick < 6 ? tick / 6f : 0;
            float distance = turnSign != 0 && tick >= 4 && tick < 4 + path.length ? path[tick - 4] : 0;
            if (hurt == 10) walk.setSpeed(1.5f);
            walk.update(Math.min(distance * 4, 1), .4f);
            float amount = Math.min(walk.speed(.5f), 1);
            float phase = walk.position(.5f);
            model.pose(phase, amount, 40 + tick + .5f, head, 0, swing, hurt, 0, 0, 0, false);
            var stack = new PoseStack();
            stack.mulPose(Axis.YP.rotationDegrees(180 - yaw));
            stack.scale(-1, -1, 1);
            stack.translate(0, -1.501f, 0);
            model.handTransform(stack, false);
            var grip = stack.last().pose().transformPosition(new Vector3f());
            System.out.printf(Locale.ROOT, "%s,%d,%.5f,%.5f,%.5f,%.1f,%.6f,%.8f,%.8f,%.8f,%.8f,%.8f,%.8f,%.8f%n",
                name, tick, distance, yaw, head, hurt, swing, amount, phase, left.rx, right.rx,
                grip.x, grip.y, grip.z);
        }
    }

    private static DynastyCharacterModel.Joint find(DynastyCharacterModel.Joint node, String name) {
        if (node.name.equals(name)) return node;
        for (var child : node.children) {
            var match = find(child, name);
            if (match != null) return match;
        }
        return null;
    }
}

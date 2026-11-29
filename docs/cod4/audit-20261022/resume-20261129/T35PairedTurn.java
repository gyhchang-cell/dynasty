import com.dynasty.army.ArmyRoster;
import com.dynasty.client.character.DynastyCharacterModel;
import com.mojang.blaze3d.vertex.PoseStack;
import com.mojang.math.Axis;
import java.util.Locale;
import net.minecraft.util.Mth;
import net.minecraft.world.entity.WalkAnimationState;
import net.minecraft.world.phys.Vec3;
import org.joml.Vector3f;

/** Runs real slot and pose functions against scripted motion, without constructing a world. */
final class T35PairedTurn {
    private static final int LAST_TICK = 94;
    private static final double MAX_STEP = .25;
    private static final double STOP_DISTANCE = .12;

    public static void main(String[] args) {
        System.out.println("formation,mode,tick,slot,owner_view_yaw,saved_yaw,blocked,hurt,goal_x,goal_z,x,z,goal_error,step,body_yaw,render_yaw,walk_amount,walk_phase,left_knee,right_knee,left_foot_x,left_foot_y,left_foot_z,right_foot_x,right_foot_y,right_foot_z,right_grip_x,right_grip_y,right_grip_z");
        for (int formation = 0; formation < 5; formation++) {
            runPair(formation, "camera", 170, 170);
            runPair(formation, "clockwise", 170, -100);
            runPair(formation, "counterclockwise", -170, 100);
        }
    }

    private static void runPair(int formation, String mode, float initialYaw, float targetYaw) {
        var front = new Actor(formation, 1, initialYaw);
        var rear = new Actor(formation, 7, initialYaw);
        // The front carrier is gated by a scripted obstruction. The rear receives no gate.
        // Both share the same slot origin and turn request, with independent client walk state.
        for (int tick = -2; tick <= LAST_TICK; tick++) {
            float cameraYaw = tick < 0 ? initialYaw : mode.equals("camera") ? -100 : targetYaw;
            float savedYaw = tick < 0 ? initialYaw : targetYaw;
            boolean turn = tick >= 0 && !mode.equals("camera");
            front.sample(mode, tick, cameraYaw, savedYaw, turn && tick < 7, turn && tick == 2);
            rear.sample(mode, tick, cameraYaw, savedYaw, false, false);
        }
    }

    private static final class Actor {
        final int formation, slot;
        final DynastyCharacterModel<?> model = new DynastyCharacterModel<>(DynastyCharacterModel.Role.GUARD);
        final WalkAnimationState walk = new WalkAnimationState();
        final DynastyCharacterModel.Joint leftKnee = find(model.root, "left_knee");
        final DynastyCharacterModel.Joint rightKnee = find(model.root, "right_knee");
        Vec3 position;
        float bodyYaw;

        Actor(int formation, int slot, float yaw) {
            this.formation = formation;
            this.slot = slot;
            position = ArmyRoster.slot(Vec3.ZERO, yaw, slot, formation);
            bodyYaw = yaw;
        }

        void sample(String mode, int tick, float cameraYaw, float savedYaw, boolean blocked, boolean hurt) {
            var target = ArmyRoster.slot(Vec3.ZERO, savedYaw, slot, formation);
            var delta = target.subtract(position);
            double distance = delta.horizontalDistance();
            double step = blocked || distance < STOP_DISTANCE ? 0 : Math.min(MAX_STEP, distance);
            Vec3 previousPosition = position;
            float previousYaw = bodyYaw;
            if (step > 0) {
                position = position.add(delta.scale(step / distance));
                float movementYaw = (float) Math.toDegrees(Math.atan2(-delta.x, delta.z));
                bodyYaw = Mth.wrapDegrees(bodyYaw + Mth.clamp(Mth.wrapDegrees(movementYaw - bodyYaw), -20, 20));
            }

            if (hurt) walk.setSpeed(1.5f);
            walk.update(Math.min((float) step * 4, 1), .4f);
            float amount = Math.min(walk.speed(.5f), 1);
            float phase = walk.position(.5f);
            float renderYaw = Mth.rotLerp(.5f, previousYaw, bodyYaw);
            model.pose(phase, amount, 120 + tick + .5f, 0, 0, 0, hurt ? 10 : 0, 0, 0, 0, false);

            Vec3 renderPosition = previousPosition.lerp(position, .5);
            var body = new PoseStack();
            body.translate(renderPosition.x, renderPosition.y, renderPosition.z);
            body.mulPose(Axis.YP.rotationDegrees(180 - renderYaw));
            body.scale(-1, -1, 1);
            body.translate(0, -1.501, 0);
            var left = body.last().pose().transformPosition(model.point("left_foot", 0, 1.95f, 0));
            var right = body.last().pose().transformPosition(model.point("right_foot", 0, 1.95f, 0));
            model.handTransform(body, false);
            var grip = body.last().pose().transformPosition(new Vector3f());
            System.out.printf(Locale.ROOT,
                "%d,%s,%d,%d,%.3f,%.3f,%b,%b,%.8f,%.8f,%.8f,%.8f,%.8f,%.8f,%.6f,%.6f,%.8f,%.8f,%.8f,%.8f",
                formation, mode, tick, slot, cameraYaw, savedYaw, blocked, hurt, target.x, target.z,
                position.x, position.z, position.distanceTo(target), step, bodyYaw, renderYaw,
                amount, phase, leftKnee.rx, rightKnee.rx);
            for (var point : new Vector3f[]{left, right, grip}) {
                System.out.printf(Locale.ROOT, ",%.8f,%.8f,%.8f", point.x, point.y, point.z);
            }
            System.out.println();
        }
    }

    private static DynastyCharacterModel.Joint find(DynastyCharacterModel.Joint joint, String name) {
        if (joint.name.equals(name)) return joint;
        for (var child : joint.children) {
            var match = find(child, name);
            if (match != null) return match;
        }
        return null;
    }
}
